from collections.abc import Generator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db import Base, get_db
from app.main import app
from app.models.auth import User, UserRole


@pytest.fixture
def school_database() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)

    def override_get_db() -> Generator[Session, None, None]:
        with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield test_session_factory
    app.dependency_overrides.clear()
    engine.dispose()


def create_account(
    factory: sessionmaker[Session],
    role: UserRole,
    email: str | None = None,
) -> User:
    with factory() as db:
        user = User(
            name=f"Test {role.value.title()}",
            email=email or f"{role.value.lower()}-{uuid4().hex}@example.test",
            password_hash=hash_password("test-password-123"),
            role=role,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def login(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "test-password-123"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_parent_and_student_access_is_limited_to_linked_records(
    school_database: sessionmaker[Session],
) -> None:
    admin = create_account(school_database, UserRole.SUPER_ADMIN)
    parent_user = create_account(school_database, UserRole.PARENT)
    second_parent_user = create_account(school_database, UserRole.PARENT)
    student_user = create_account(school_database, UserRole.STUDENT)
    unrelated_student_user = create_account(school_database, UserRole.STUDENT)

    with TestClient(app) as client:
        admin_headers = {"Authorization": f"Bearer {login(client, admin.email)}"}
        parent_headers = {"Authorization": f"Bearer {login(client, parent_user.email)}"}
        student_headers = {"Authorization": f"Bearer {login(client, student_user.email)}"}
        unrelated_headers = {
            "Authorization": f"Bearer {login(client, unrelated_student_user.email)}"
        }

        year_response = client.post(
            "/api/v1/academic-years",
            headers=admin_headers,
            json={
                "name": "2026-2027",
                "start_date": "2026-04-01",
                "end_date": "2027-03-31",
                "is_current": True,
            },
        )
        assert year_response.status_code == 201, year_response.text
        year_id = year_response.json()["id"]

        class_response = client.post(
            "/api/v1/classes",
            headers=admin_headers,
            json={"name": "Class 1", "display_order": 1},
        )
        assert class_response.status_code == 201, class_response.text
        class_id = class_response.json()["id"]

        section_response = client.post(
            "/api/v1/sections",
            headers=admin_headers,
            json={"class_id": class_id, "name": "A"},
        )
        assert section_response.status_code == 201, section_response.text
        section_id = section_response.json()["id"]

        student_response = client.post(
            "/api/v1/students",
            headers=admin_headers,
            json={
                "user_id": student_user.id.hex,
                "admission_number": f"ADM-{uuid4().hex[:8]}",
                "first_name": "Asha",
                "last_name": "Student",
                "date_of_birth": "2018-05-10",
                "gender": "FEMALE",
                "admission_date": "2026-04-01",
            },
        )
        assert student_response.status_code == 201, student_response.text
        student_id = student_response.json()["id"]

        unrelated_response = client.post(
            "/api/v1/students",
            headers=admin_headers,
            json={
                "user_id": unrelated_student_user.id.hex,
                "admission_number": f"ADM-{uuid4().hex[:8]}",
                "first_name": "Other",
                "last_name": "Student",
                "date_of_birth": "2018-07-12",
                "admission_date": "2026-04-01",
            },
        )
        assert unrelated_response.status_code == 201, unrelated_response.text
        unrelated_student_id = unrelated_response.json()["id"]

        parent_profile = client.post(
            "/api/v1/parents",
            headers=admin_headers,
            json={"user_id": parent_user.id.hex, "occupation": "Engineer"},
        )
        assert parent_profile.status_code == 201, parent_profile.text
        parent_candidates = client.get(
            "/api/v1/users/profile-candidates?role=PARENT", headers=admin_headers
        )
        assert parent_candidates.status_code == 200, parent_candidates.text
        assert [candidate["id"] for candidate in parent_candidates.json()] == [
            str(second_parent_user.id)
        ]
        assert (
            client.get(
                "/api/v1/users/profile-candidates?role=PARENT", headers=parent_headers
            ).status_code
            == 403
        )
        parent_role_change = client.patch(
            f"/api/v1/users/{parent_user.id}/role",
            headers=admin_headers,
            json={"role": "ADMIN"},
        )
        assert parent_role_change.status_code == 409
        second_parent_profile = client.post(
            "/api/v1/parents",
            headers=admin_headers,
            json={"user_id": second_parent_user.id.hex, "occupation": "Teacher"},
        )
        assert second_parent_profile.status_code == 201, second_parent_profile.text

        guardian_response = client.post(
            f"/api/v1/students/{student_id}/guardians",
            headers=admin_headers,
            json={
                "parent_id": parent_profile.json()["id"],
                "relationship": "Mother",
                "is_primary": True,
                "can_pay_fees": True,
            },
        )
        assert guardian_response.status_code == 201, guardian_response.text
        second_guardian_response = client.post(
            f"/api/v1/students/{student_id}/guardians",
            headers=admin_headers,
            json={
                "parent_id": second_parent_profile.json()["id"],
                "relationship": "Father",
                "is_primary": True,
                "can_pay_fees": False,
            },
        )
        assert second_guardian_response.status_code == 201, second_guardian_response.text
        guardians = client.get(f"/api/v1/students/{student_id}/guardians", headers=admin_headers)
        assert guardians.status_code == 200
        assert len(guardians.json()) == 2
        assert sum(guardian["is_primary"] for guardian in guardians.json()) == 1

        enrollment_response = client.post(
            "/api/v1/enrollments",
            headers=admin_headers,
            json={
                "student_id": student_id,
                "academic_year_id": year_id,
                "class_id": class_id,
                "section_id": section_id,
                "roll_number": "1",
            },
        )
        assert enrollment_response.status_code == 201, enrollment_response.text
        assert enrollment_response.json()["school_class"]["name"] == "Class 1"

        children_response = client.get("/api/v1/parents/me/students", headers=parent_headers)
        assert children_response.status_code == 200, children_response.text
        assert [item["student"]["id"] for item in children_response.json()] == [student_id]
        assert children_response.json()[0]["student"]["enrollments"][0]["roll_number"] == "1"

        parent_access = client.get(f"/api/v1/students/{student_id}", headers=parent_headers)
        assert parent_access.status_code == 200
        assert (
            client.get(
                f"/api/v1/students/{unrelated_student_id}",
                headers=parent_headers,
            ).status_code
            == 403
        )
        assert client.get("/api/v1/parents", headers=parent_headers).status_code == 403

        own_student = client.get("/api/v1/students/me", headers=student_headers)
        assert own_student.status_code == 200, own_student.text
        assert own_student.json()["id"] == student_id
        assert (
            client.get(
                f"/api/v1/students/{unrelated_student_id}",
                headers=student_headers,
            ).status_code
            == 403
        )
        unrelated_profile = client.get("/api/v1/students/me", headers=unrelated_headers)
        assert unrelated_profile.status_code == 200
        assert unrelated_profile.json()["id"] == unrelated_student_id
        assert client.get("/api/v1/students", headers=student_headers).status_code == 403
        assert (
            client.delete(
                f"/api/v1/students/{student_id}",
                headers=admin_headers,
            ).status_code
            == 409
        )
        duplicate_enrollment = client.post(
            "/api/v1/enrollments",
            headers=admin_headers,
            json={
                "student_id": student_id,
                "academic_year_id": year_id,
                "class_id": class_id,
                "section_id": section_id,
                "roll_number": "2",
            },
        )
        assert duplicate_enrollment.status_code == 409
        completed_enrollment = client.patch(
            f"/api/v1/enrollments/{enrollment_response.json()['id']}",
            headers=admin_headers,
            json={"status": "COMPLETED"},
        )
        assert completed_enrollment.status_code == 200
        archived_student = client.delete(f"/api/v1/students/{student_id}", headers=admin_headers)
        assert archived_student.status_code == 204


def test_current_academic_year_is_unique_and_date_order_is_validated(
    school_database: sessionmaker[Session],
) -> None:
    admin = create_account(school_database, UserRole.SUPER_ADMIN)
    with TestClient(app) as client:
        headers = {"Authorization": f"Bearer {login(client, admin.email)}"}
        first = client.post(
            "/api/v1/academic-years",
            headers=headers,
            json={
                "name": "2025-2026",
                "start_date": "2025-04-01",
                "end_date": "2026-03-31",
                "is_current": True,
            },
        )
        second = client.post(
            "/api/v1/academic-years",
            headers=headers,
            json={
                "name": "2026-2027",
                "start_date": "2026-04-01",
                "end_date": "2027-03-31",
                "is_current": True,
            },
        )
        invalid = client.post(
            "/api/v1/academic-years",
            headers=headers,
            json={
                "name": "Invalid year",
                "start_date": "2027-04-01",
                "end_date": "2027-04-01",
            },
        )

        assert first.status_code == 201
        assert second.status_code == 201
        assert invalid.status_code == 422
        years = client.get("/api/v1/academic-years", headers=headers)
        assert years.status_code == 200
        assert sum(year["is_current"] for year in years.json()) == 1


def test_profile_creation_is_restricted_to_super_admin(
    school_database: sessionmaker[Session],
) -> None:
    super_admin = create_account(school_database, UserRole.SUPER_ADMIN)
    admin = create_account(school_database, UserRole.ADMIN)
    parent_user = create_account(school_database, UserRole.PARENT)
    other_parent_user = create_account(school_database, UserRole.PARENT)
    teacher_user = create_account(school_database, UserRole.TEACHER)

    with TestClient(app) as client:
        super_admin_headers = {"Authorization": f"Bearer {login(client, super_admin.email)}"}
        admin_headers = {"Authorization": f"Bearer {login(client, admin.email)}"}

        student = client.post(
            "/api/v1/students",
            headers=super_admin_headers,
            json={
                "admission_number": f"ADM-{uuid4().hex[:8]}",
                "first_name": "Asha",
                "last_name": "Student",
                "date_of_birth": "2018-05-10",
                "admission_date": "2026-04-01",
            },
        )
        parent = client.post(
            "/api/v1/parents",
            headers=super_admin_headers,
            json={"user_id": parent_user.id.hex},
        )
        assert student.status_code == 201, student.text
        assert parent.status_code == 201, parent.text

        student_payload = {
            "admission_number": f"ADM-{uuid4().hex[:8]}",
            "first_name": "Other",
            "last_name": "Student",
            "date_of_birth": "2018-05-10",
            "admission_date": "2026-04-01",
        }
        assert (
            client.post("/api/v1/students", headers=admin_headers, json=student_payload).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/parents",
                headers=admin_headers,
                json={"user_id": other_parent_user.id.hex},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/staff",
                headers=admin_headers,
                json={
                    "user_id": teacher_user.id.hex,
                    "employee_number": f"EMP-{uuid4().hex[:8]}",
                    "designation": "Teacher",
                    "joined_on": "2026-04-01",
                },
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/students/{student.json()['id']}/guardians",
                headers=admin_headers,
                json={
                    "parent_id": parent.json()["id"],
                    "relationship": "Parent",
                    "is_primary": True,
                    "can_pay_fees": True,
                },
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/users/profile-candidates?role=PARENT",
                headers=admin_headers,
            ).status_code
            == 403
        )


def test_school_features_enforce_assignment_scope_and_publish_complete_results(
    school_database: sessionmaker[Session],
) -> None:
    admin = create_account(school_database, UserRole.SUPER_ADMIN)
    school_admin = create_account(school_database, UserRole.ADMIN)
    teacher = create_account(school_database, UserRole.TEACHER)
    parent = create_account(school_database, UserRole.PARENT)
    unrelated_parent = create_account(school_database, UserRole.PARENT)
    student_user = create_account(school_database, UserRole.STUDENT)

    with TestClient(app) as client:
        admin_headers = {"Authorization": f"Bearer {login(client, admin.email)}"}
        school_admin_headers = {"Authorization": f"Bearer {login(client, school_admin.email)}"}
        teacher_headers = {"Authorization": f"Bearer {login(client, teacher.email)}"}
        parent_headers = {"Authorization": f"Bearer {login(client, parent.email)}"}
        unrelated_headers = {"Authorization": f"Bearer {login(client, unrelated_parent.email)}"}

        year = client.post(
            "/api/v1/academic-years",
            headers=admin_headers,
            json={
                "name": "2026-2027",
                "start_date": "2026-04-01",
                "end_date": "2027-03-31",
                "is_current": True,
            },
        ).json()
        school_class = client.post(
            "/api/v1/classes",
            headers=admin_headers,
            json={"name": "Class 2", "display_order": 2},
        ).json()
        section = client.post(
            "/api/v1/sections",
            headers=admin_headers,
            json={"class_id": school_class["id"], "name": "A"},
        ).json()
        other_section = client.post(
            "/api/v1/sections",
            headers=admin_headers,
            json={"class_id": school_class["id"], "name": "B"},
        ).json()
        student = client.post(
            "/api/v1/students",
            headers=admin_headers,
            json={
                "user_id": student_user.id.hex,
                "admission_number": f"ADM-{uuid4().hex[:8]}",
                "first_name": "Asha",
                "last_name": "Student",
                "date_of_birth": "2018-05-10",
                "admission_date": "2026-04-01",
            },
        ).json()
        parent_profile = client.post(
            "/api/v1/parents",
            headers=admin_headers,
            json={"user_id": parent.id.hex},
        ).json()
        client.post(
            f"/api/v1/students/{student['id']}/guardians",
            headers=admin_headers,
            json={
                "parent_id": parent_profile["id"],
                "relationship": "Parent",
                "is_primary": True,
                "can_pay_fees": True,
            },
        )
        enrollment = client.post(
            "/api/v1/enrollments",
            headers=admin_headers,
            json={
                "student_id": student["id"],
                "academic_year_id": year["id"],
                "class_id": school_class["id"],
                "section_id": section["id"],
                "roll_number": "1",
            },
        ).json()
        other_student = client.post(
            "/api/v1/students",
            headers=admin_headers,
            json={
                "admission_number": f"ADM-{uuid4().hex[:8]}",
                "first_name": "Other",
                "last_name": "Student",
                "date_of_birth": "2018-06-11",
                "admission_date": "2026-04-01",
            },
        ).json()
        client.post(
            "/api/v1/enrollments",
            headers=admin_headers,
            json={
                "student_id": other_student["id"],
                "academic_year_id": year["id"],
                "class_id": school_class["id"],
                "section_id": other_section["id"],
                "roll_number": "1",
            },
        )
        staff_candidates = client.get("/api/v1/staff/candidates", headers=admin_headers)
        assert staff_candidates.status_code == 200
        assert teacher.email in {item["email"] for item in staff_candidates.json()}
        staff = client.post(
            "/api/v1/staff",
            headers=admin_headers,
            json={
                "user_id": teacher.id.hex,
                "employee_number": f"EMP-{uuid4().hex[:8]}",
                "designation": "Teacher",
                "joined_on": "2026-04-01",
                "specialization": "Mathematics",
            },
        )
        assert staff.status_code == 201, staff.text
        teacher_id = staff.json()["teacher_profile"]["id"]
        assert client.get("/api/v1/staff", headers=admin_headers).status_code == 200
        updated_staff = client.patch(
            f"/api/v1/staff/{staff.json()['id']}",
            headers=admin_headers,
            json={"designation": "Senior Teacher"},
        )
        assert updated_staff.status_code == 200
        assert updated_staff.json()["designation"] == "Senior Teacher"
        assert teacher.email not in {
            item["email"]
            for item in client.get("/api/v1/staff/candidates", headers=admin_headers).json()
        }
        subject = client.post(
            "/api/v1/subjects",
            headers=admin_headers,
            json={"name": "Mathematics", "code": f"MATH-{uuid4().hex[:4]}"},
        ).json()
        assert client.get("/api/v1/subjects", headers=teacher_headers).status_code == 200
        assignment_payload = {
            "academic_year_id": year["id"],
            "section_id": section["id"],
            "subject_id": subject["id"],
            "teacher_id": teacher_id,
        }
        assert (
            client.post(
                "/api/v1/teaching-assignments",
                headers=teacher_headers,
                json=assignment_payload,
            ).status_code
            == 403
        )
        assignment = client.post(
            "/api/v1/teaching-assignments",
            headers=school_admin_headers,
            json=assignment_payload,
        )
        assert assignment.status_code == 201, assignment.text
        assert client.get("/api/v1/teaching-assignments", headers=admin_headers).status_code == 200
        assert (
            client.get(
                f"/api/v1/sections/{section['id']}/enrollments?academic_year_id={year['id']}",
                headers=teacher_headers,
            ).status_code
            == 200
        )

        restricted_attendance = client.get(
            f"/api/v1/attendance?section_id={other_section['id']}&session_date=2026-10-01",
            headers=teacher_headers,
        )
        assert restricted_attendance.status_code == 403
        assert (
            client.put(
                "/api/v1/attendance/bulk",
                headers=school_admin_headers,
                json={
                    "section_id": section["id"],
                    "session_date": "2026-10-01",
                    "records": [
                        {
                            "enrollment_id": enrollment["id"],
                            "status": "LATE",
                            "remarks": "Bus delay",
                        }
                    ],
                },
            ).status_code
            == 403
        )
        attendance = client.put(
            "/api/v1/attendance/bulk",
            headers=teacher_headers,
            json={
                "section_id": section["id"],
                "session_date": "2026-10-01",
                "records": [
                    {
                        "enrollment_id": enrollment["id"],
                        "status": "LATE",
                        "remarks": "Bus delay",
                    }
                ],
            },
        )
        assert attendance.status_code == 200, attendance.text
        assert attendance.json()[0]["status"] == "LATE"
        duplicate_attendance = client.put(
            "/api/v1/attendance/bulk",
            headers=teacher_headers,
            json={
                "section_id": section["id"],
                "session_date": "2026-10-01",
                "records": [
                    {
                        "enrollment_id": enrollment["id"],
                        "status": "LATE",
                        "remarks": "Bus delay",
                    }
                ],
            },
        )
        assert duplicate_attendance.status_code == 200
        assert len(duplicate_attendance.json()) == 1
        family_attendance = client.get(
            f"/api/v1/attendance/my?student_id={student['id']}",
            headers=parent_headers,
        )
        assert family_attendance.status_code == 200
        assert family_attendance.json()[0]["status"] == "LATE"
        assert (
            client.get(
                f"/api/v1/attendance?section_id={section['id']}&session_date=2026-10-01",
                headers=teacher_headers,
            ).status_code
            == 200
        )
        assert (
            client.get(
                f"/api/v1/attendance/my?student_id={student['id']}",
                headers=unrelated_headers,
            ).status_code
            == 403
        )

        examination_payload = {
            "academic_year_id": year["id"],
            "section_id": section["id"],
            "name": "Term 1",
            "starts_on": "2026-10-10",
            "ends_on": "2026-10-10",
            "subjects": [
                {
                    "subject_id": subject["id"],
                    "exam_date": "2026-10-10",
                    "max_marks": 100,
                    "passing_marks": 35,
                }
            ],
        }
        assert (
            client.post(
                "/api/v1/examinations",
                headers=school_admin_headers,
                json=examination_payload,
            ).status_code
            == 403
        )
        exam = client.post(
            "/api/v1/examinations",
            headers=teacher_headers,
            json=examination_payload,
        )
        assert exam.status_code == 201, exam.text
        assert (
            client.get(
                f"/api/v1/examinations?section_id={section['id']}",
                headers=teacher_headers,
            ).status_code
            == 200
        )
        exam_subject_id = exam.json()["exam_subjects"][0]["id"]
        missing_marks_publish = client.post(
            f"/api/v1/examinations/{exam.json()['id']}/publish",
            headers=admin_headers,
        )
        assert missing_marks_publish.status_code == 409
        assert (
            client.put(
                f"/api/v1/examinations/{exam.json()['id']}/marks",
                headers=school_admin_headers,
                json={
                    "exam_subject_id": exam_subject_id,
                    "marks": [{"enrollment_id": enrollment["id"], "marks_obtained": "82.25"}],
                },
            ).status_code
            == 403
        )
        excessive_marks = client.put(
            f"/api/v1/examinations/{exam.json()['id']}/marks",
            headers=teacher_headers,
            json={
                "exam_subject_id": exam_subject_id,
                "marks": [{"enrollment_id": enrollment["id"], "marks_obtained": "100.01"}],
            },
        )
        assert excessive_marks.status_code == 422
        marks = client.put(
            f"/api/v1/examinations/{exam.json()['id']}/marks",
            headers=teacher_headers,
            json={
                "exam_subject_id": exam_subject_id,
                "marks": [{"enrollment_id": enrollment["id"], "marks_obtained": "82.25"}],
            },
        )
        assert marks.status_code == 200, marks.text
        assert marks.json()[0]["marks_obtained"] == "82.25"
        saved_marks = client.get(
            f"/api/v1/examinations/{exam.json()['id']}/marks?exam_subject_id={exam_subject_id}",
            headers=teacher_headers,
        )
        assert saved_marks.status_code == 200
        assert saved_marks.json()[0]["marks_obtained"] == "82.25"
        published = client.post(
            f"/api/v1/examinations/{exam.json()['id']}/publish",
            headers=teacher_headers,
        )
        assert published.status_code == 200
        family_results = client.get(
            f"/api/v1/examinations/my-results?student_id={student['id']}",
            headers=parent_headers,
        )
        assert family_results.status_code == 200
        assert family_results.json()[0]["subjects"][0]["marks_obtained"] == "82.25"

        second_subject = client.post(
            "/api/v1/subjects",
            headers=admin_headers,
            json={"name": "Science", "code": f"SCI-{uuid4().hex[:4]}"},
        ).json()
        second_assignment = client.post(
            "/api/v1/teaching-assignments",
            headers=school_admin_headers,
            json={
                "academic_year_id": year["id"],
                "section_id": section["id"],
                "subject_id": second_subject["id"],
                "teacher_id": teacher_id,
            },
        )
        assert second_assignment.status_code == 201
        first_period = client.post(
            "/api/v1/timetable",
            headers=school_admin_headers,
            json={
                "teaching_assignment_id": assignment.json()["id"],
                "day_of_week": 0,
                "starts_at": "09:00",
                "ends_at": "10:00",
                "room": "101",
            },
        )
        assert first_period.status_code == 201, first_period.text
        updated_period = client.patch(
            f"/api/v1/timetable/{first_period.json()['id']}",
            headers=school_admin_headers,
            json={"room": None},
        )
        assert updated_period.status_code == 200
        assert updated_period.json()["room"] is None
        overlap = client.post(
            "/api/v1/timetable",
            headers=school_admin_headers,
            json={
                "teaching_assignment_id": second_assignment.json()["id"],
                "day_of_week": 0,
                "starts_at": "09:30",
                "ends_at": "10:30",
            },
        )
        assert overlap.status_code == 409
        assert (
            client.post(
                "/api/v1/timetable",
                headers=teacher_headers,
                json={
                    "teaching_assignment_id": assignment.json()["id"],
                    "day_of_week": 1,
                    "starts_at": "09:00",
                    "ends_at": "10:00",
                },
            ).status_code
            == 403
        )
        family_timetable = client.get(
            f"/api/v1/timetable?student_id={student['id']}",
            headers=parent_headers,
        )
        assert family_timetable.status_code == 200
        assert len(family_timetable.json()) == 1
        assert (
            client.delete(
                f"/api/v1/timetable/{first_period.json()['id']}",
                headers=school_admin_headers,
            ).status_code
            == 204
        )

        notice_payload = {
            "section_id": section["id"],
            "audience": "GUARDIANS",
            "category": "ACADEMIC",
            "title": "Term dates",
            "body": "Term begins Monday.",
        }
        assert (
            client.post(
                "/api/v1/notifications/broadcast",
                headers=teacher_headers,
                json=notice_payload,
            ).status_code
            == 403
        )
        broadcast = client.post(
            "/api/v1/notifications/broadcast",
            headers=school_admin_headers,
            json=notice_payload,
        )
        assert broadcast.status_code == 201, broadcast.text
        assert broadcast.json()["recipient_count"] == 1
        notices = client.get("/api/v1/notifications", headers=parent_headers)
        assert notices.status_code == 200
        assert [item["title"] for item in notices.json()] == ["Term dates"]
        assert client.get("/api/v1/notifications", headers=unrelated_headers).json() == []
        assert (
            client.patch(
                f"/api/v1/notifications/{notices.json()[0]['id']}/read",
                headers=parent_headers,
            ).status_code
            == 200
        )
        student_notice = client.post(
            "/api/v1/notifications/broadcast",
            headers=school_admin_headers,
            json={
                "section_id": section["id"],
                "audience": "STUDENTS",
                "title": "Exam reminder",
                "body": "Bring your stationery.",
            },
        )
        assert student_notice.status_code == 201
        assert student_notice.json()["recipient_count"] == 1
        student_headers = {"Authorization": f"Bearer {login(client, student_user.email)}"}
        assert (
            client.get("/api/v1/notifications", headers=student_headers).json()[0]["title"]
            == "Exam reminder"
        )
