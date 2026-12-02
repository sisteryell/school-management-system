"use client";

import { useEffect, useState, type FormEvent } from "react";

import { useSession } from "@/components/auth/session-provider";

type AcademicYear = { id: string; name: string; is_current: boolean };
type Section = { id: string; name: string; class_id: string };
type SchoolClass = { id: string; name: string; is_active: boolean };
type Subject = { id: string; name: string; code: string; is_active: boolean };
type Candidate = { id: string; name: string; email: string; role: string };
type Teacher = { id: string; specialization: string | null };
type Staff = {
  id: string;
  user_id: string;
  employee_number: string;
  designation: string;
  status: string;
  user: Candidate;
  teacher_profile: Teacher | null;
};
type Assignment = {
  id: string;
  academic_year_id: string;
  section_id: string;
  subject_id: string;
  teacher_id: string;
  academic_year: AcademicYear;
  section: Section;
  subject: Subject;
  teacher: Teacher;
};
type Enrollment = {
  id: string;
  roll_number: string;
  student: { id: string; first_name: string; last_name: string; admission_number: string };
};
type Attendance = { enrollment_id: string; status: string; remarks: string | null };
type ExamSubject = {
  id: string;
  subject_id: string;
  subject: Subject;
  exam_date: string;
  max_marks: number;
  passing_marks: number;
};
type Examination = {
  id: string;
  section_id: string;
  academic_year_id: string;
  name: string;
  starts_on: string;
  ends_on: string;
  status: string;
  exam_subjects: ExamSubject[];
};
type Mark = { enrollment_id: string; marks_obtained: number; remarks: string | null };
type TimetableEntry = {
  id: string;
  teaching_assignment_id: string;
  day_of_week: number;
  starts_at: string;
  ends_at: string;
  room: string | null;
  teaching_assignment: Assignment;
};
type Notice = {
  id: string;
  category: string;
  title: string;
  body: string;
  created_at: string;
};

type Tab = "setup" | "attendance" | "exams" | "timetable" | "notices";
type ExamSubjectDraft = {
  subject_id: string;
  exam_date: string;
  max_marks: string;
  passing_marks: string;
};

const fieldClass =
  "mt-1.5 w-full rounded-xl border border-stone-300 bg-white px-3 py-2.5 text-sm text-stone-900 outline-none focus:border-red-800 focus:ring-4 focus:ring-red-800/10";
const labelClass = "block text-sm font-semibold text-stone-700";
const tabs: { value: Tab; label: string }[] = [
  { value: "setup", label: "Staff and subjects" },
  { value: "attendance", label: "Attendance" },
  { value: "exams", label: "Examinations" },
  { value: "timetable", label: "Timetable" },
  { value: "notices", label: "Notices" },
];
const attendanceStatuses = ["PRESENT", "ABSENT", "LATE", "EXCUSED"];
const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

async function responseError(response: Response): Promise<Error> {
  const body = (await response.json().catch(() => null)) as
    | { detail?: string | { msg?: string }[] }
    | null;
  if (typeof body?.detail === "string") return new Error(body.detail);
  if (Array.isArray(body?.detail)) {
    return new Error(body.detail.map((issue) => issue.msg).filter(Boolean).join(" "));
  }
  return new Error(`Request failed (${response.status})`);
}

function today(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(
    now.getDate(),
  ).padStart(2, "0")}`;
}

function sectionLabel(section: Section, classes: SchoolClass[]): string {
  const className = classes.find((item) => item.id === section.class_id)?.name ?? "Class";
  return `${className} · Section ${section.name}`;
}

function SchoolCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-5 sm:p-6">
      <h2 className="text-lg font-bold text-stone-900">{title}</h2>
      {children}
    </section>
  );
}

export function SchoolWorkspace() {
  const { apiFetch, user } = useSession();
  const isAdmin = user?.role === "ADMIN" || user?.role === "SUPER_ADMIN";
  const isSuperAdmin = user?.role === "SUPER_ADMIN";
  const canManageAcademicRecords = isSuperAdmin || user?.role === "TEACHER";
  const [tab, setTab] = useState<Tab>("setup");
  const [years, setYears] = useState<AcademicYear[]>([]);
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [sections, setSections] = useState<Section[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [staff, setStaff] = useState<Staff[]>([]);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [exams, setExams] = useState<Examination[]>([]);
  const [timetable, setTimetable] = useState<TimetableEntry[]>([]);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [loadError, setLoadError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);

  const [candidateId, setCandidateId] = useState("");
  const [employeeNumber, setEmployeeNumber] = useState("");
  const [designation, setDesignation] = useState("");
  const [joinedOn, setJoinedOn] = useState(today());
  const [specialization, setSpecialization] = useState("");
  const [subjectName, setSubjectName] = useState("");
  const [subjectCode, setSubjectCode] = useState("");
  const [assignmentYear, setAssignmentYear] = useState("");
  const [assignmentClass, setAssignmentClass] = useState("");
  const [assignmentSection, setAssignmentSection] = useState("");
  const [assignmentSubject, setAssignmentSubject] = useState("");
  const [assignmentTeacher, setAssignmentTeacher] = useState("");

  const [attendanceAssignmentId, setAttendanceAssignmentId] = useState("");
  const [attendanceDate, setAttendanceDate] = useState(today());
  const [roster, setRoster] = useState<Enrollment[]>([]);
  const [attendance, setAttendance] = useState<Record<string, string>>({});
  const [attendanceRemarks, setAttendanceRemarks] = useState<Record<string, string>>({});

  const [examSection, setExamSection] = useState("");
  const [examYear, setExamYear] = useState("");
  const [examName, setExamName] = useState("");
  const [examStart, setExamStart] = useState(today());
  const [examEnd, setExamEnd] = useState(today());
  const [examSubjects, setExamSubjects] = useState<ExamSubjectDraft[]>([
    { subject_id: "", exam_date: today(), max_marks: "100", passing_marks: "35" },
  ]);
  const [selectedExamId, setSelectedExamId] = useState("");
  const [selectedExamSubjectId, setSelectedExamSubjectId] = useState("");
  const [markValues, setMarkValues] = useState<Record<string, string>>({});

  const [timetableAssignmentId, setTimetableAssignmentId] = useState("");
  const [editingTimetableId, setEditingTimetableId] = useState("");
  const [timetableDay, setTimetableDay] = useState("0");
  const [timetableStart, setTimetableStart] = useState("09:00");
  const [timetableEnd, setTimetableEnd] = useState("09:45");
  const [timetableRoom, setTimetableRoom] = useState("");

  const [noticeSection, setNoticeSection] = useState("");
  const [noticeAudience, setNoticeAudience] = useState("STUDENTS");
  const [noticeTitle, setNoticeTitle] = useState("");
  const [noticeBody, setNoticeBody] = useState("");

  useEffect(() => {
    let active = true;
    async function loadWorkspace() {
      if (!user) return;
      try {
        const basePaths = [
          "/academic-years",
          "/sections",
          "/subjects",
          "/teaching-assignments?limit=100",
          "/examinations?limit=100",
          "/timetable",
          "/notifications?limit=20",
          "/classes?include_inactive=true",
        ];
        const adminPaths = isAdmin ? ["/staff?limit=100"] : [];
        const profilePaths = isSuperAdmin ? ["/staff/candidates?limit=100"] : [];
        const responses = await Promise.all(
          [...basePaths, ...adminPaths, ...profilePaths].map((path) => apiFetch(path)),
        );
        const failed = responses.find((response) => !response.ok);
        if (failed) throw await responseError(failed);
        const data = await Promise.all(responses.map((response) => response.json())) as unknown[];
        if (!active) return;
        setLoadError("");
        setYears(data[0] as AcademicYear[]);
        setSections(data[1] as Section[]);
        setSubjects(data[2] as Subject[]);
        setAssignments(data[3] as Assignment[]);
        setExams(data[4] as Examination[]);
        setTimetable(data[5] as TimetableEntry[]);
        setNotices(data[6] as Notice[]);
        setClasses(data[7] as SchoolClass[]);
        const staffIndex = basePaths.length;
        const candidateIndex = staffIndex + adminPaths.length;
        if (isAdmin) {
          setStaff(data[staffIndex] as Staff[]);
        }
        if (isSuperAdmin) setCandidates(data[candidateIndex] as Candidate[]);
        const currentYearId =
          (data[0] as AcademicYear[]).find((year) => year.is_current)?.id ?? "";
        const firstAssignment = (data[3] as Assignment[])[0];
        const currentAssignment =
          (data[3] as Assignment[]).find((item) => item.academic_year_id === currentYearId) ??
          firstAssignment;
        const firstSection = isAdmin
          ? (data[1] as Section[])[0]?.id ?? ""
          : currentAssignment?.section_id ?? "";
        const defaultYear = isAdmin
          ? currentYearId || firstAssignment?.academic_year_id || ""
          : currentAssignment?.academic_year_id || currentYearId;
        setAssignmentYear((current) => current || currentYearId);
        setAssignmentSection((current) => current || firstSection);
        setAssignmentClass(
          (current) =>
            current ||
            (data[1] as Section[]).find((section) => section.id === firstSection)?.class_id ||
            "",
        );
        setExamYear((current) => current || defaultYear);
        setExamSection((current) => current || firstSection);
        setNoticeSection((current) => current || firstSection);
        setAttendanceAssignmentId((current) => current || firstAssignment?.id || "");
        setTimetableAssignmentId((current) => current || firstAssignment?.id || "");
        setSelectedExamId((current) => current || (data[4] as Examination[])[0]?.id || "");
      } catch (reason) {
        if (active) {
          setLoadError(
            reason instanceof Error ? reason.message : "Unable to load school records.",
          );
        }
      }
    }
    void loadWorkspace();
    return () => {
      active = false;
    };
  }, [apiFetch, isAdmin, isSuperAdmin, refresh, user]);

  const attendanceAssignment = assignments.find((item) => item.id === attendanceAssignmentId);
  const currentExam = exams.find((item) => item.id === selectedExamId);
  const currentExamSubject = currentExam?.exam_subjects.find(
    (item) => item.id === selectedExamSubjectId,
  );
  const availableExamSubjects = subjects.filter((item) =>
    isAdmin
      ? item.is_active
      : assignments.some(
          (assignment) =>
            assignment.section_id === examSection &&
            assignment.academic_year_id === examYear &&
            assignment.subject_id === item.id,
        ),
  );
  const examSections = isAdmin
    ? sections.map((item) => [item.id, sectionLabel(item, classes)] as [string, string])
    : [
        ...new Map(
          assignments.map((item) => [item.section_id, sectionLabel(item.section, classes)]),
        ).entries(),
      ];
  const examYears = isAdmin
    ? years.map((item) => [item.id, item.name] as [string, string])
    : [...new Map(assignments.map((item) => [item.academic_year_id, item.academic_year.name])).entries()];
  const noticeSections = isAdmin
    ? sections.map((item) => [item.id, sectionLabel(item, classes)] as [string, string])
    : [
        ...new Map(
          assignments
            .filter((item) => item.academic_year_id === years.find((year) => year.is_current)?.id)
            .map((item) => [item.section_id, sectionLabel(item.section, classes)]),
        ).entries(),
      ];

  async function submit(
    event: FormEvent<HTMLFormElement>,
    path: string,
    method: string,
    body: unknown,
    success: string,
    afterSuccess?: () => void,
  ) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const response = await apiFetch(path, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!response.ok) throw await responseError(response);
      setMessage(success);
      afterSuccess?.();
      setRefresh((value) => value + 1);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "The request could not be completed.");
    } finally {
      setBusy(false);
    }
  }

  async function updateResource(path: string, body: unknown, success: string) {
    setBusy(true);
    setMessage("");
    try {
      const response = await apiFetch(path, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!response.ok) throw await responseError(response);
      setMessage(success);
      setRefresh((value) => value + 1);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "The update could not be completed.");
    } finally {
      setBusy(false);
    }
  }

  async function loadAttendance() {
    if (!attendanceAssignment) return;
    setBusy(true);
    setMessage("");
    try {
      const [rosterResponse, attendanceResponse] = await Promise.all([
        apiFetch(
          `/sections/${attendanceAssignment.section_id}/enrollments?academic_year_id=${attendanceAssignment.academic_year_id}`,
        ),
        apiFetch(
          `/attendance?section_id=${attendanceAssignment.section_id}&session_date=${attendanceDate}`,
        ),
      ]);
      if (!rosterResponse.ok) throw await responseError(rosterResponse);
      if (!attendanceResponse.ok) throw await responseError(attendanceResponse);
      const students = (await rosterResponse.json()) as Enrollment[];
      const existing = (await attendanceResponse.json()) as Attendance[];
      const statuses = Object.fromEntries(students.map((row) => [row.id, "PRESENT"]));
      const remarks = Object.fromEntries(students.map((row) => [row.id, ""]));
      for (const row of existing) {
        statuses[row.enrollment_id] = row.status;
        remarks[row.enrollment_id] = row.remarks ?? "";
      }
      setRoster(students);
      setAttendance(statuses);
      setAttendanceRemarks(remarks);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Unable to load attendance roster.");
    } finally {
      setBusy(false);
    }
  }

  async function saveAttendance() {
    if (!attendanceAssignment || !roster.length) return;
    setBusy(true);
    setMessage("");
    try {
      const response = await apiFetch("/attendance/bulk", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          section_id: attendanceAssignment.section_id,
          session_date: attendanceDate,
          records: roster.map((row) => ({
            enrollment_id: row.id,
            status: attendance[row.id],
            remarks: attendanceRemarks[row.id] || null,
          })),
        }),
      });
      if (!response.ok) throw await responseError(response);
      setMessage("Attendance saved.");
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Attendance could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function loadMarks() {
    if (!currentExam || !selectedExamSubjectId) return;
    setBusy(true);
    setMessage("");
    try {
      const [rosterResponse, marksResponse] = await Promise.all([
        apiFetch(
          `/sections/${currentExam.section_id}/enrollments?academic_year_id=${currentExam.academic_year_id}`,
        ),
        apiFetch(
          `/examinations/${currentExam.id}/marks?exam_subject_id=${selectedExamSubjectId}`,
        ),
      ]);
      if (!rosterResponse.ok) throw await responseError(rosterResponse);
      if (!marksResponse.ok) throw await responseError(marksResponse);
      const students = (await rosterResponse.json()) as Enrollment[];
      const marks = (await marksResponse.json()) as Mark[];
      const values = Object.fromEntries(students.map((row) => [row.id, ""]));
      for (const row of marks) values[row.enrollment_id] = String(row.marks_obtained);
      setRoster(students);
      setMarkValues(values);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Unable to load student marks.");
    } finally {
      setBusy(false);
    }
  }

  async function saveMarks() {
    if (!currentExam || !selectedExamSubjectId || !roster.length) return;
    if (roster.some((row) => markValues[row.id] === "" || markValues[row.id] === undefined)) {
      setMessage("Enter marks for every active student before saving.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const response = await apiFetch(`/examinations/${currentExam.id}/marks`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          exam_subject_id: selectedExamSubjectId,
          marks: roster.map((row) => ({
            enrollment_id: row.id,
            marks_obtained: markValues[row.id],
          })),
        }),
      });
      if (!response.ok) throw await responseError(response);
      setMessage("Marks saved.");
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Marks could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function deleteTimetableEntry(id: string) {
    setBusy(true);
    setMessage("");
    try {
      const response = await apiFetch(`/timetable/${id}`, { method: "DELETE" });
      if (!response.ok) throw await responseError(response);
      setMessage("Timetable entry removed.");
      setRefresh((value) => value + 1);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Unable to remove timetable entry.");
    } finally {
      setBusy(false);
    }
  }

  const availableMarkSubjects = currentExam?.exam_subjects ?? [];

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">School operations</p>
        <h1 className="mt-2 text-3xl font-black tracking-tight text-stone-950">
          Teaching and student records
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-stone-600">
          Manage staff, attendance, assessments, timetables, and in-app notices. Access is
          restricted by role and assigned class.
        </p>
      </header>

      <nav aria-label="School operations" className="flex gap-2 overflow-x-auto border-b border-stone-200">
        {tabs.map((item) => (
          <button
            className={`shrink-0 border-b-2 px-4 py-3 text-sm font-semibold ${
              tab === item.value
                ? "border-red-900 text-red-950"
                : "border-transparent text-stone-500 hover:text-stone-900"
            }`}
            key={item.value}
            onClick={() => {
              setTab(item.value);
              setMessage("");
            }}
            type="button"
          >
            {item.label}
          </button>
        ))}
      </nav>

      {loadError && (
        <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900" role="alert">
          {loadError}
        </p>
      )}
      {message && (
        <p className="rounded-xl border border-stone-200 bg-white px-4 py-3 text-sm text-stone-700" aria-live="polite">
          {message}
        </p>
      )}

      {tab === "setup" && (
        <div className="grid gap-5 xl:grid-cols-2">
          {isAdmin ? (
            <SchoolCard title="Staff profiles">
              {isSuperAdmin ? (
                <>
              <form
                className="mt-4 grid gap-4 sm:grid-cols-2"
                onSubmit={(event) =>
                  void submit(
                    event,
                    "/staff",
                    "POST",
                    {
                      user_id: candidateId,
                      employee_number: employeeNumber,
                      designation,
                      joined_on: joinedOn,
                      ...(candidates.find((item) => item.id === candidateId)?.role === "TEACHER"
                        ? { specialization }
                        : {}),
                    },
                    "Staff profile created.",
                  )
                }
              >
                <label className={labelClass}>
                  Account
                  <select className={fieldClass} value={candidateId} onChange={(event) => setCandidateId(event.target.value)} required>
                    <option value="">Select an eligible account</option>
                    {candidates.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name} · {item.role}
                      </option>
                    ))}
                  </select>
                </label>
                <label className={labelClass}>
                  Employee number
                  <input className={fieldClass} value={employeeNumber} onChange={(event) => setEmployeeNumber(event.target.value)} required />
                </label>
                <label className={labelClass}>
                  Designation
                  <input className={fieldClass} value={designation} onChange={(event) => setDesignation(event.target.value)} required />
                </label>
                <label className={labelClass}>
                  Joined on
                  <input className={fieldClass} type="date" value={joinedOn} onChange={(event) => setJoinedOn(event.target.value)} required />
                </label>
                {candidates.find((item) => item.id === candidateId)?.role === "TEACHER" && (
                  <label className={labelClass}>
                    Specialization
                    <input className={fieldClass} value={specialization} onChange={(event) => setSpecialization(event.target.value)} />
                  </label>
                )}
                <button className="self-end rounded-xl bg-red-950 px-4 py-3 text-sm font-bold text-white disabled:opacity-50" disabled={busy || !candidates.length} type="submit">
                  Add staff profile
                </button>
              </form>
              {!candidates.length && (
                <p className="mt-3 text-sm text-stone-500">
                  No eligible accounts are available. Create an ADMIN, ACCOUNTANT, or TEACHER user account first.
                </p>
              )}
                </>
              ) : (
                <p className="mt-3 text-sm text-stone-600">
                  Staff profiles can only be created by a super administrator.
                </p>
              )}
              <div className="mt-6 divide-y divide-stone-100 border-t border-stone-100">
                {staff.map((item) => (
                  <div className="flex items-center justify-between gap-3 py-3 text-sm" key={item.id}>
                    <span className="font-semibold text-stone-800">{item.user.name}</span>
                    <span className="flex items-center gap-3 text-stone-500">
                      {item.employee_number} · {item.designation} · {item.status}
                      <button
                        className="text-xs font-semibold text-red-800 hover:underline disabled:opacity-50"
                        disabled={busy}
                        onClick={() =>
                          void updateResource(`/staff/${item.id}`, {
                            status: item.status === "ACTIVE" ? "INACTIVE" : "ACTIVE",
                          }, `Staff profile ${item.status === "ACTIVE" ? "deactivated" : "reactivated"}.`)
                        }
                        type="button"
                      >
                        {item.status === "ACTIVE" ? "Deactivate" : "Reactivate"}
                      </button>
                    </span>
                  </div>
                ))}
              </div>
            </SchoolCard>
          ) : (
            <SchoolCard title="My teaching assignments">
              <AssignmentList assignments={assignments} classes={classes} />
            </SchoolCard>
          )}

          {isAdmin && (
            <SchoolCard title="Create subject">
              <form
                className="mt-4 grid gap-4 sm:grid-cols-2"
                onSubmit={(event) =>
                  void submit(
                    event,
                    "/subjects",
                    "POST",
                    { name: subjectName, code: subjectCode },
                    "Subject created.",
                  )
                }
              >
                <label className={labelClass}>
                  Subject name
                  <input className={fieldClass} value={subjectName} onChange={(event) => setSubjectName(event.target.value)} required />
                </label>
                <label className={labelClass}>
                  Code
                  <input className={fieldClass} value={subjectCode} onChange={(event) => setSubjectCode(event.target.value)} required />
                </label>
                <button className="rounded-xl bg-red-950 px-4 py-3 text-sm font-bold text-white disabled:opacity-50" disabled={busy} type="submit">
                  Add subject
                </button>
              </form>
              <div className="mt-5 flex flex-wrap gap-2">
                {subjects.map((item) => (
                  <span className="inline-flex items-center gap-2 rounded-full bg-stone-100 px-3 py-1.5 text-xs font-semibold text-stone-700" key={item.id}>
                    {item.name} · {item.code} {item.is_active ? "" : "(inactive)"}
                    <button
                      className="text-red-800 hover:underline disabled:opacity-50"
                      disabled={busy}
                      onClick={() =>
                        void updateResource(`/subjects/${item.id}`, { is_active: !item.is_active }, `Subject ${item.is_active ? "deactivated" : "reactivated"}.`)
                      }
                      type="button"
                    >
                      {item.is_active ? "Deactivate" : "Reactivate"}
                    </button>
                  </span>
                ))}
              </div>
            </SchoolCard>
          )}

          {isAdmin && (
            <SchoolCard title="Assign a teacher">
              <form
                className="mt-4 grid gap-4 sm:grid-cols-2"
                onSubmit={(event) =>
                  void submit(
                    event,
                    "/teaching-assignments",
                    "POST",
                    {
                      academic_year_id: assignmentYear,
                      section_id: assignmentSection,
                      subject_id: assignmentSubject,
                      teacher_id: assignmentTeacher,
                    },
                    "Teaching assignment created.",
                  )
                }
              >
                <SelectField label="Academic year" value={assignmentYear} onChange={setAssignmentYear} options={years.map((item) => [item.id, item.name])} />
              <SelectField
                label="Class"
                value={assignmentClass}
                onChange={(classId) => {
                  setAssignmentClass(classId);
                  setAssignmentSection(
                    sections.find((section) => section.class_id === classId)?.id ?? "",
                  );
                }}
                options={classes
                  .filter((item) => item.is_active)
                  .map((item) => [item.id, item.name])}
              />
              <SelectField
                label="Section"
                value={assignmentSection}
                onChange={setAssignmentSection}
                options={sections
                  .filter((item) => item.class_id === assignmentClass)
                  .map((item) => [item.id, sectionLabel(item, classes)])}
              />
                <SelectField label="Subject" value={assignmentSubject} onChange={setAssignmentSubject} options={subjects.filter((item) => item.is_active).map((item) => [item.id, `${item.name} (${item.code})`])} />
                <SelectField label="Teacher" value={assignmentTeacher} onChange={setAssignmentTeacher} options={staff.filter((item) => item.teacher_profile && item.status === "ACTIVE").map((item) => [item.teacher_profile!.id, item.user.name])} />
                <button className="rounded-xl bg-red-950 px-4 py-3 text-sm font-bold text-white disabled:opacity-50" disabled={busy} type="submit">
                  Save assignment
                </button>
              </form>
              <div className="mt-4">
                <AssignmentList assignments={assignments} classes={classes} />
              </div>
            </SchoolCard>
          )}
        </div>
      )}

      {tab === "attendance" && (
        <SchoolCard title="Record attendance">
          <div className="mt-4 flex flex-wrap items-end gap-3">
            <SelectField label="Class assignment" value={attendanceAssignmentId} onChange={setAttendanceAssignmentId} options={assignments.map((item) => [item.id, `${sectionLabel(item.section, classes)} · ${item.academic_year.name}`])} />
            <label className={labelClass}>
              Date
              <input className={fieldClass} type="date" value={attendanceDate} onChange={(event) => setAttendanceDate(event.target.value)} />
            </label>
            <button className="rounded-xl border border-stone-300 px-4 py-2.5 text-sm font-bold text-stone-800 disabled:opacity-50" disabled={busy || !attendanceAssignmentId} onClick={() => void loadAttendance()} type="button">
              Load class
            </button>
          </div>
          {!!roster.length && (
            <div className="mt-5 overflow-x-auto">
              <table className="w-full min-w-[560px] text-left text-sm">
                <thead className="border-b border-stone-200 text-xs uppercase text-stone-500">
                  <tr><th className="py-3 pr-3">Student</th><th className="py-3 pr-3">Roll</th><th className="py-3 pr-3">Status</th><th className="py-3">Remarks</th></tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {roster.map((row) => (
                    <tr key={row.id}>
                      <td className="py-3 pr-3 font-semibold">{row.student.first_name} {row.student.last_name}</td>
                      <td className="py-3 pr-3">{row.roll_number}</td>
                      <td className="py-3 pr-3">
                        {canManageAcademicRecords ? (
                          <select className="rounded-lg border border-stone-300 px-2 py-2" value={attendance[row.id] ?? "PRESENT"} onChange={(event) => setAttendance((current) => ({ ...current, [row.id]: event.target.value }))}>
                            {attendanceStatuses.map((status) => <option key={status}>{status}</option>)}
                          </select>
                        ) : (
                          attendance[row.id] ?? "PRESENT"
                        )}
                      </td>
                      <td className="py-3">
                        {canManageAcademicRecords ? (
                          <input className="w-full rounded-lg border border-stone-300 px-2 py-2" value={attendanceRemarks[row.id] ?? ""} onChange={(event) => setAttendanceRemarks((current) => ({ ...current, [row.id]: event.target.value }))} />
                        ) : (
                          attendanceRemarks[row.id] || "—"
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {canManageAcademicRecords && (
                <button className="mt-4 rounded-xl bg-red-950 px-4 py-3 text-sm font-bold text-white disabled:opacity-50" disabled={busy} onClick={() => void saveAttendance()} type="button">
                  Save attendance
                </button>
              )}
            </div>
          )}
          {!assignments.length && <EmptyState>No active class assignments are available for this account.</EmptyState>}
        </SchoolCard>
      )}

      {tab === "exams" && (
        <div className="grid gap-5 xl:grid-cols-2">
          <SchoolCard title="Create examination">
            {canManageAcademicRecords ? (
              <form
                className="mt-4 grid gap-4 sm:grid-cols-2"
                onSubmit={(event) =>
                  void submit(
                    event,
                    "/examinations",
                    "POST",
                    {
                      academic_year_id: examYear,
                      section_id: examSection,
                      name: examName,
                      starts_on: examStart,
                      ends_on: examEnd,
                      subjects: examSubjects.map((item) => ({
                        subject_id: item.subject_id,
                        exam_date: item.exam_date,
                        max_marks: Number(item.max_marks),
                        passing_marks: Number(item.passing_marks),
                      })),
                    },
                    "Examination created as a draft.",
                  )
                }
              >
                <label className={labelClass}>Name<input className={fieldClass} value={examName} onChange={(event) => setExamName(event.target.value)} required /></label>
                <SelectField label="Academic year" value={examYear} onChange={setExamYear} options={examYears} />
                <SelectField label="Section" value={examSection} onChange={setExamSection} options={examSections} />
                <label className={labelClass}>Starts<input className={fieldClass} type="date" value={examStart} onChange={(event) => setExamStart(event.target.value)} required /></label>
                <label className={labelClass}>Ends<input className={fieldClass} type="date" value={examEnd} onChange={(event) => setExamEnd(event.target.value)} required /></label>
                <div className="space-y-4 sm:col-span-2">
                  {examSubjects.map((item, index) => (
                    <div className="grid gap-3 rounded-xl border border-stone-200 p-3 sm:grid-cols-2" key={index}>
                      <SelectField
                        label={`Subject ${index + 1}`}
                        value={item.subject_id}
                        onChange={(value) =>
                          setExamSubjects((current) =>
                            current.map((subject, subjectIndex) =>
                              subjectIndex === index ? { ...subject, subject_id: value } : subject,
                            ),
                          )
                        }
                        options={availableExamSubjects
                          .filter((subject) => !examSubjects.some((chosen, chosenIndex) => chosen.subject_id === subject.id && chosenIndex !== index))
                          .map((subject) => [subject.id, `${subject.name} (${subject.code})`])}
                      />
                      <label className={labelClass}>Exam date<input className={fieldClass} type="date" value={item.exam_date} onChange={(event) => setExamSubjects((current) => current.map((subject, subjectIndex) => subjectIndex === index ? { ...subject, exam_date: event.target.value } : subject))} required /></label>
                      <label className={labelClass}>Maximum marks<input className={fieldClass} type="number" min="1" value={item.max_marks} onChange={(event) => setExamSubjects((current) => current.map((subject, subjectIndex) => subjectIndex === index ? { ...subject, max_marks: event.target.value } : subject))} required /></label>
                      <label className={labelClass}>Passing marks<input className={fieldClass} type="number" min="0" value={item.passing_marks} onChange={(event) => setExamSubjects((current) => current.map((subject, subjectIndex) => subjectIndex === index ? { ...subject, passing_marks: event.target.value } : subject))} required /></label>
                      {examSubjects.length > 1 && <button className="text-left text-xs font-semibold text-red-800 hover:underline" onClick={() => setExamSubjects((current) => current.filter((_, subjectIndex) => subjectIndex !== index))} type="button">Remove subject</button>}
                    </div>
                  ))}
                  {examSubjects.length < 40 && (
                    <button className="rounded-lg border border-stone-300 px-3 py-2 text-sm font-semibold text-stone-700" onClick={() => setExamSubjects((current) => [...current, { subject_id: "", exam_date: examStart, max_marks: "100", passing_marks: "35" }])} type="button">
                      Add another subject
                    </button>
                  )}
                </div>
                <button className="self-end rounded-xl bg-red-950 px-4 py-3 text-sm font-bold text-white disabled:opacity-50" disabled={busy} type="submit">Create draft</button>
              </form>
            ) : (
              <p className="mt-3 text-sm text-stone-600">
                Examinations and results can only be managed by teachers.
              </p>
            )}
          </SchoolCard>
          <SchoolCard title="Enter marks and publish results">
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <SelectField label="Examination" value={selectedExamId} onChange={(value) => { setSelectedExamId(value); setSelectedExamSubjectId(""); setRoster([]); }} options={exams.map((item) => [item.id, `${item.name} · ${item.status}`])} />
              <SelectField label="Subject" value={selectedExamSubjectId} onChange={(value) => { setSelectedExamSubjectId(value); setRoster([]); }} options={availableMarkSubjects.map((item) => [item.id, item.subject.name])} />
            </div>
            {currentExam && (
              <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
                <span className="text-stone-600">{currentExam.name} · {currentExam.status}</span>
                {canManageAcademicRecords && currentExam.status === "DRAFT" && (
                  <button
                    className="rounded-lg border border-red-200 px-3 py-2 font-semibold text-red-900 disabled:opacity-50"
                    disabled={busy}
                    onClick={() => {
                      void (async () => {
                        setBusy(true);
                        setMessage("");
                        try {
                          const response = await apiFetch(`/examinations/${currentExam.id}/publish`, { method: "POST" });
                          if (!response.ok) throw await responseError(response);
                          setMessage("Results published and visible to families.");
                          setRefresh((value) => value + 1);
                        } catch (reason) {
                          setMessage(reason instanceof Error ? reason.message : "Unable to publish results.");
                        } finally {
                          setBusy(false);
                        }
                      })();
                    }}
                    type="button"
                  >
                    Publish results
                  </button>
                )}
              </div>
            )}
            {canManageAcademicRecords && currentExam && currentExam.status === "DRAFT" && selectedExamSubjectId && (
              <>
                <button className="mt-4 rounded-xl border border-stone-300 px-4 py-2.5 text-sm font-bold text-stone-800 disabled:opacity-50" disabled={busy} onClick={() => void loadMarks()} type="button">Load roster and saved marks</button>
                {!!roster.length && (
                  <div className="mt-4 space-y-3">
                    <div className="grid grid-cols-[1fr_120px] gap-3 border-b border-stone-200 pb-2 text-xs font-bold uppercase text-stone-500"><span>Student</span><span>Marks</span></div>
                    {roster.map((row) => (
                      <label className="grid grid-cols-[1fr_120px] items-center gap-3 text-sm" key={row.id}>
                        <span>{row.student.first_name} {row.student.last_name} · {row.roll_number}</span>
                        <input className="rounded-lg border border-stone-300 px-2 py-2" max={currentExamSubject?.max_marks} min="0" step="0.01" type="number" value={markValues[row.id] ?? ""} onChange={(event) => setMarkValues((current) => ({ ...current, [row.id]: event.target.value }))} />
                      </label>
                    ))}
                    <button className="rounded-xl bg-red-950 px-4 py-3 text-sm font-bold text-white disabled:opacity-50" disabled={busy} onClick={() => void saveMarks()} type="button">Save marks</button>
                  </div>
                )}
              </>
            )}
            <div className="mt-5 divide-y divide-stone-100 border-t border-stone-100">
              {exams.map((item) => (
                <div className="flex justify-between gap-3 py-3 text-sm" key={item.id}>
                  <span className="font-semibold">{item.name}</span><span className="text-stone-500">{item.status} · {item.exam_subjects.length} subject(s)</span>
                </div>
              ))}
              {!exams.length && <EmptyState>No examinations created yet.</EmptyState>}
            </div>
          </SchoolCard>
        </div>
      )}

      {tab === "timetable" && (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
          {isAdmin && (
            <SchoolCard title="Add timetable period">
              <form
                className="mt-4 grid gap-4"
                onSubmit={(event) =>
                  void submit(
                    event,
                    editingTimetableId ? `/timetable/${editingTimetableId}` : "/timetable",
                    editingTimetableId ? "PATCH" : "POST",
                    editingTimetableId
                      ? {
                          day_of_week: Number(timetableDay),
                          starts_at: timetableStart,
                          ends_at: timetableEnd,
                          room: timetableRoom || null,
                        }
                      : {
                          teaching_assignment_id: timetableAssignmentId,
                          day_of_week: Number(timetableDay),
                          starts_at: timetableStart,
                          ends_at: timetableEnd,
                          room: timetableRoom || null,
                        },
                    editingTimetableId ? "Timetable period updated." : "Timetable period saved.",
                    () => setEditingTimetableId(""),
                  )
                }
              >
                {!editingTimetableId && <SelectField label="Teaching assignment" value={timetableAssignmentId} onChange={setTimetableAssignmentId} options={assignments.map((item) => [item.id, `${sectionLabel(item.section, classes)} · ${item.subject.name}`])} />}
                <SelectField label="Day" value={timetableDay} onChange={setTimetableDay} options={weekdays.map((item, index) => [String(index), item])} />
                <div className="grid grid-cols-2 gap-3">
                  <label className={labelClass}>Starts<input className={fieldClass} type="time" value={timetableStart} onChange={(event) => setTimetableStart(event.target.value)} required /></label>
                  <label className={labelClass}>Ends<input className={fieldClass} type="time" value={timetableEnd} onChange={(event) => setTimetableEnd(event.target.value)} required /></label>
                </div>
                <label className={labelClass}>Room<input className={fieldClass} value={timetableRoom} onChange={(event) => setTimetableRoom(event.target.value)} /></label>
                <div className="flex flex-wrap gap-2">
                  <button className="rounded-xl bg-red-950 px-4 py-3 text-sm font-bold text-white disabled:opacity-50" disabled={busy} type="submit">{editingTimetableId ? "Save changes" : "Add period"}</button>
                  {editingTimetableId && <button className="rounded-xl border border-stone-300 px-4 py-3 text-sm font-bold text-stone-700" onClick={() => setEditingTimetableId("")} type="button">Cancel edit</button>}
                </div>
              </form>
            </SchoolCard>
          )}
          <SchoolCard title="Weekly timetable">
            <div className="mt-4 divide-y divide-stone-100">
              {timetable.map((item) => (
                <div className="flex items-center justify-between gap-4 py-3" key={item.id}>
                  <div>
                    <p className="font-semibold text-stone-900">{weekdays[item.day_of_week]} · {item.starts_at.slice(0, 5)}–{item.ends_at.slice(0, 5)}</p>
                    <p className="mt-1 text-sm text-stone-500">{sectionLabel(item.teaching_assignment.section, classes)} · {item.teaching_assignment.subject.name}{item.room ? ` · Room ${item.room}` : ""}</p>
                  </div>
                  {isAdmin && <button className="text-xs font-semibold text-red-800 hover:underline" disabled={busy} onClick={() => void deleteTimetableEntry(item.id)} type="button">Remove</button>}
                  {isAdmin && <button className="text-xs font-semibold text-stone-700 hover:underline" disabled={busy} onClick={() => {
                    setEditingTimetableId(item.id);
                    setTimetableAssignmentId(item.teaching_assignment_id);
                    setTimetableDay(String(item.day_of_week));
                    setTimetableStart(item.starts_at.slice(0, 5));
                    setTimetableEnd(item.ends_at.slice(0, 5));
                    setTimetableRoom(item.room ?? "");
                  }} type="button">Edit</button>}
                </div>
              ))}
              {!timetable.length && <EmptyState>No timetable periods have been configured.</EmptyState>}
            </div>
          </SchoolCard>
        </div>
      )}

      {tab === "notices" && (
        <div className="grid gap-5 xl:grid-cols-2">
          {isAdmin && <SchoolCard title="Send a section notice">
            <form
              className="mt-4 space-y-4"
              onSubmit={(event) =>
                void submit(
                  event,
                  "/notifications/broadcast",
                  "POST",
                  {
                    section_id: noticeSection,
                    audience: noticeAudience,
                    category: "ACADEMIC",
                    title: noticeTitle,
                    body: noticeBody,
                  },
                  "Notice delivered to the selected audience.",
                )
              }
            >
              <SelectField label="Section" value={noticeSection} onChange={setNoticeSection} options={noticeSections} />
              <SelectField label="Audience" value={noticeAudience} onChange={setNoticeAudience} options={[["STUDENTS", "Students"], ["GUARDIANS", "Guardians"]]} />
              <label className={labelClass}>Title<input className={fieldClass} maxLength={160} value={noticeTitle} onChange={(event) => setNoticeTitle(event.target.value)} required /></label>
              <label className={labelClass}>Message<textarea className={fieldClass} maxLength={2000} rows={4} value={noticeBody} onChange={(event) => setNoticeBody(event.target.value)} required /></label>
              <button className="rounded-xl bg-red-950 px-4 py-3 text-sm font-bold text-white disabled:opacity-50" disabled={busy} type="submit">Send notice</button>
            </form>
          </SchoolCard>}
          <SchoolCard title="Recent notices">
            <div className="mt-4 divide-y divide-stone-100">
              {notices.map((item) => (
                <article className="py-3" key={item.id}>
                  <h3 className="font-semibold text-stone-900">{item.title}</h3>
                  <p className="mt-1 whitespace-pre-wrap text-sm leading-6 text-stone-600">{item.body}</p>
                  <p className="mt-1 text-xs text-stone-400">{new Date(item.created_at).toLocaleString()}</p>
                </article>
              ))}
              {!notices.length && <EmptyState>No notices have been sent to this account.</EmptyState>}
            </div>
          </SchoolCard>
        </div>
      )}
    </div>
  );
}

function AssignmentList({
  assignments,
  classes,
}: {
  assignments: Assignment[];
  classes: SchoolClass[];
}) {
  return (
    <div className="divide-y divide-stone-100 border-t border-stone-100">
      {assignments.map((item) => (
        <div className="flex flex-wrap justify-between gap-2 py-3 text-sm" key={item.id}>
          <span className="font-semibold text-stone-800">{sectionLabel(item.section, classes)} · {item.subject.name}</span>
          <span className="text-stone-500">{item.academic_year.name}</span>
        </div>
      ))}
      {!assignments.length && <EmptyState>No teaching assignments are configured yet.</EmptyState>}
    </div>
  );
}

function SelectField({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: [string, string][];
}) {
  return (
    <label className={labelClass}>
      {label}
      <select className={fieldClass} value={value} onChange={(event) => onChange(event.target.value)} required>
        <option value="">Choose…</option>
        {options.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select>
    </label>
  );
}

function EmptyState({ children }: { children: React.ReactNode }) {
  return <p className="py-4 text-sm text-stone-500">{children}</p>;
}
