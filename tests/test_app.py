import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest
from fastapi.testclient import TestClient

# Each test run uses an isolated SQLite database.
os.environ.setdefault('SESSION_SECRET', 'test-session-secret-change-me')
import app as application

@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / 'test_scholars.db'
    monkeypatch.setattr(application, 'DB_PATH', db)
    application.init_db()
    application.init_extended_db()
    with TestClient(application.app) as c:
        login(c, 'admin@scholars.local', 'Scholars@123')
        c.post('/demo-data/load')
        c.get('/logout')
        yield c


def login(client, email, password):
    return client.post('/login', data={'email': email, 'password': password}, follow_redirects=False)


def test_health_endpoint(client):
    response = client.get('/health')
    assert response.status_code == 200
    assert response.json()['status'] == 'ok'


def test_login_portal_screen_has_all_roles(client):
    response = client.get('/login')
    assert response.status_code == 200
    for role in ('School Admin', 'Teacher', 'Student', 'Guardian'):
        assert role in response.text


def test_role_logins_redirect_to_separate_portals(client):
    cases = [
        ('admin@scholars.local', 'Scholars@123', '/'),
        ('teacher@scholars.local', 'Teacher@123', '/teacher'),
        ('student@scholars.local', 'Student@123', '/student'),
        ('guardian@scholars.local', 'Guardian@123', '/guardian'),
    ]
    for email, password, target in cases:
        response = login(client, email, password)
        assert response.status_code == 303
        assert response.headers['location'] == target
        client.get('/logout')


def test_invalid_login_is_rejected(client):
    response = login(client, 'admin@scholars.local', 'wrong-password')
    assert response.status_code == 200
    assert 'incorrect' in response.text.lower()


def test_role_boundary_blocks_student_from_admin_students(client):
    login(client, 'student@scholars.local', 'Student@123')
    response = client.get('/students')
    assert response.status_code == 403


def test_unauthenticated_user_is_redirected(client):
    response = client.get('/workflow', follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'] == '/login'


def test_intent_unknown_is_safe_no_action(client):
    intent, response = application.detect_intent('please do something unusual')
    assert intent == 'unknown'
    assert 'No school record has been changed' in response

@pytest.mark.parametrize('message,expected', [
    ('I am blocked and need help', 'blocked_help'),
    ('I completed the work', 'progress_update'),
    ('Please create assignment', 'create_assignment'),
    ('I want to submit my answer', 'submission'),
    ('Please cancel this assignment', 'cancel_assignment'),
])
def test_intent_classification(message, expected):
    assert application.detect_intent(message)[0] == expected


def test_assignment_parser_flags_missing_fields():
    parsed = application.parse_assignment_text('Title: Fractions\nInstructions: Solve all sums')
    assert parsed['title'] == 'Fractions'
    assert 'Due date' in parsed['ambiguities']
    assert 'Target class' in parsed['ambiguities']
    assert parsed['confidence'] == 'Low'


def test_sample_data_action_is_admin_only(client):
    login(client, 'student@scholars.local', 'Student@123')
    response = client.post('/demo-data/load', follow_redirects=False)
    assert response.status_code == 403


def test_sample_data_load_is_repeatable_without_duplicate_named_records(client):
    login(client, 'admin@scholars.local', 'Scholars@123')
    first = client.post('/demo-data/load', follow_redirects=False)
    assert first.status_code == 303
    assert first.headers['location'] == '/?sample_data=loaded'
    with application.connect() as db:
        before = db.execute("SELECT COUNT(*) FROM students WHERE name='Aarav Sharma'").fetchone()[0]
    second = client.post('/demo-data/load', follow_redirects=False)
    assert second.status_code == 303
    with application.connect() as db:
        after = db.execute("SELECT COUNT(*) FROM students WHERE name='Aarav Sharma'").fetchone()[0]
    assert before == after == 1


def test_each_role_can_open_its_own_home(client):
    pages = [
        ('admin@scholars.local', 'Scholars@123', '/'),
        ('teacher@scholars.local', 'Teacher@123', '/teacher'),
        ('student@scholars.local', 'Student@123', '/student'),
        ('guardian@scholars.local', 'Guardian@123', '/guardian'),
    ]
    for email, password, path in pages:
        login(client, email, password)
        response = client.get(path)
        assert response.status_code == 200
        client.get('/logout')


def test_workflow_page_renders_structured_steps(client):
    login(client, 'admin@scholars.local', 'Scholars@123')
    response = client.get('/workflow')
    assert response.status_code == 200
    assert '01 · SCHOOL SETUP' in response.text
    assert '08 · GOVERNANCE' in response.text


def test_teacher_cannot_create_assignment_for_another_class(client):
    login(client, 'teacher@scholars.local', 'Teacher@123')
    with application.connect() as db:
        grade9 = db.execute("SELECT id FROM classes WHERE name='Grade 9'").fetchone()['id']
    response = client.post('/assignments', data={
        'title': 'Out of scope', 'subject': 'Math', 'instructions': 'Test',
        'due_date': '2026-12-20', 'class_id': grade9
    })
    assert response.status_code == 403
