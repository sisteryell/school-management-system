"use client";

import { useEffect, useState } from "react";

import { useSession } from "@/components/auth/session-provider";

type Student = {
  id: string;
  first_name: string;
  last_name: string;
  admission_number: string;
};
type ChildLink = {
  student: Student;
  relationship: string;
};
type Attendance = {
  student: Student;
  session_date: string;
  status: string;
  remarks: string | null;
  academic_year: { name: string };
  section: { name: string };
};
type ExamResult = {
  examination_id: string;
  examination_name: string;
  academic_year: { name: string };
  student: Student;
  subjects: {
    subject: { name: string; code: string };
    exam_date: string;
    marks_obtained: number | null;
    max_marks: number;
    passing_marks: number;
    passed: boolean | null;
  }[];
};
type Timetable = {
  id: string;
  day_of_week: number;
  starts_at: string;
  ends_at: string;
  room: string | null;
  teaching_assignment: {
    section: { name: string };
    subject: { name: string };
    teacher: { specialization: string | null };
  };
};
type Notice = {
  id: string;
  title: string;
  body: string;
  category: string;
  created_at: string;
  read_at: string | null;
};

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

export function MySchool() {
  const { apiFetch, user } = useSession();
  const isParent = user?.role === "PARENT";
  const [children, setChildren] = useState<ChildLink[]>([]);
  const [selectedStudentId, setSelectedStudentId] = useState("");
  const [attendance, setAttendance] = useState<Attendance[]>([]);
  const [results, setResults] = useState<ExamResult[]>([]);
  const [timetable, setTimetable] = useState<Timetable[]>([]);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyNotification, setBusyNotification] = useState("");

  useEffect(() => {
    let active = true;
    async function loadChildren() {
      if (!user) return;
      try {
        if (isParent) {
          const response = await apiFetch("/parents/me/students");
          if (!response.ok) throw await responseError(response);
          const links = (await response.json()) as ChildLink[];
          if (!active) return;
          setError("");
          setChildren(links);
          setSelectedStudentId((current) => current || links[0]?.student.id || "");
        } else {
          const response = await apiFetch("/students/me");
          if (!response.ok) throw await responseError(response);
          const student = (await response.json()) as Student;
          if (!active) return;
          setError("");
          setChildren([{ student, relationship: "Student" }]);
          setSelectedStudentId(student.id);
        }
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to load student records.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadChildren();
    return () => {
      active = false;
    };
  }, [apiFetch, isParent, user]);

  useEffect(() => {
    if (!selectedStudentId) return;
    let active = true;
    async function loadRecords() {
      setLoading(true);
      setError("");
      try {
        const query = `?student_id=${encodeURIComponent(selectedStudentId)}`;
        const responses = await Promise.all([
          apiFetch(`/attendance/my${query}`),
          apiFetch(`/examinations/my-results${query}`),
          apiFetch(`/timetable${query}`),
          apiFetch("/notifications?limit=50"),
        ]);
        const failed = responses.find((response) => !response.ok);
        if (failed) throw await responseError(failed);
        const data = await Promise.all(responses.map((response) => response.json())) as unknown[];
        if (!active) return;
        setAttendance(data[0] as Attendance[]);
        setResults(data[1] as ExamResult[]);
        setTimetable(data[2] as Timetable[]);
        setNotices(data[3] as Notice[]);
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to load school records.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadRecords();
    return () => {
      active = false;
    };
  }, [apiFetch, selectedStudentId]);

  async function markRead(id: string) {
    setBusyNotification(id);
    setError("");
    try {
      const response = await apiFetch(`/notifications/${id}/read`, { method: "PATCH" });
      if (!response.ok) throw await responseError(response);
      setNotices((current) =>
        current.map((notice) =>
          notice.id === id ? { ...notice, read_at: new Date().toISOString() } : notice,
        ),
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to mark the notice as read.");
    } finally {
      setBusyNotification("");
    }
  }

  const selectedStudent = children.find((item) => item.student.id === selectedStudentId)?.student;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">Student portal</p>
          <h1 className="mt-2 text-3xl font-black tracking-tight text-stone-950">My school</h1>
          <p className="mt-2 text-sm text-stone-600">Attendance, published results, timetable, and school notices.</p>
        </div>
        {isParent && children.length > 1 && (
          <label className="block min-w-56 text-sm font-semibold text-stone-700">
            Select child
            <select
              className="mt-1.5 w-full rounded-xl border border-stone-300 bg-white px-3 py-2.5 text-sm"
              value={selectedStudentId}
              onChange={(event) => setSelectedStudentId(event.target.value)}
            >
              {children.map((item) => (
                <option key={item.student.id} value={item.student.id}>
                  {item.student.first_name} {item.student.last_name}
                </option>
              ))}
            </select>
          </label>
        )}
      </header>

      {selectedStudent && (
        <section className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-red-950 px-5 py-4 text-white">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-red-200">
              {isParent ? "Selected student" : "Student"}
            </p>
            <p className="mt-1 text-lg font-bold">
              {selectedStudent.first_name} {selectedStudent.last_name}
            </p>
          </div>
          <p className="text-sm text-red-100">Admission no. {selectedStudent.admission_number}</p>
        </section>
      )}

      {error && (
        <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900" role="alert">
          {error}
        </p>
      )}
      {loading && <p className="text-sm text-stone-500">Loading your school records…</p>}

      <div className="grid gap-5 xl:grid-cols-2">
        <section className="rounded-2xl border border-stone-200 bg-white p-5 sm:p-6">
          <h2 className="text-lg font-bold text-stone-900">Attendance</h2>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[520px] text-left text-sm">
              <thead className="border-b border-stone-200 text-xs uppercase text-stone-500">
                <tr><th className="py-3 pr-3">Date</th>{isParent && <th className="py-3 pr-3">Student</th>}<th className="py-3 pr-3">Class</th><th className="py-3">Status</th></tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {attendance.map((item, index) => (
                  <tr key={`${item.session_date}-${item.student.id}-${index}`}>
                    <td className="py-3 pr-3">{item.session_date}</td>
                    {isParent && <td className="py-3 pr-3">{item.student.first_name} {item.student.last_name}</td>}
                    <td className="py-3 pr-3">{item.academic_year.name} · {item.section.name}</td>
                    <td className="py-3"><StatusBadge value={item.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!attendance.length && !loading && <EmptyState>No attendance records are available.</EmptyState>}
          </div>
        </section>

        <section className="rounded-2xl border border-stone-200 bg-white p-5 sm:p-6">
          <h2 className="text-lg font-bold text-stone-900">Timetable</h2>
          <div className="mt-4 divide-y divide-stone-100">
            {timetable.map((item) => (
              <div className="flex justify-between gap-3 py-3" key={item.id}>
                <div>
                  <p className="font-semibold text-stone-900">
                    {weekdays[item.day_of_week]} · {item.starts_at.slice(0, 5)}–{item.ends_at.slice(0, 5)}
                  </p>
                  <p className="mt-1 text-sm text-stone-500">
                    {item.teaching_assignment.subject.name} · {item.teaching_assignment.section.name}
                    {item.room ? ` · Room ${item.room}` : ""}
                  </p>
                </div>
              </div>
            ))}
            {!timetable.length && !loading && <EmptyState>No timetable has been published for this student.</EmptyState>}
          </div>
        </section>

        <section className="rounded-2xl border border-stone-200 bg-white p-5 sm:p-6">
          <h2 className="text-lg font-bold text-stone-900">Published examination results</h2>
          <div className="mt-4 space-y-5">
            {results.map((result) => (
              <article className="border-t border-stone-100 pt-4" key={result.examination_id}>
                <h3 className="font-semibold text-stone-900">{result.examination_name}</h3>
                <p className="mt-1 text-xs text-stone-500">{result.academic_year.name}</p>
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full min-w-[420px] text-left text-sm">
                    <thead className="text-xs uppercase text-stone-500"><tr><th className="py-2 pr-3">Subject</th><th className="py-2 pr-3">Marks</th><th className="py-2">Result</th></tr></thead>
                    <tbody className="divide-y divide-stone-100">
                      {result.subjects.map((subject) => (
                        <tr key={`${result.examination_id}-${subject.subject.code}`}>
                          <td className="py-2 pr-3">{subject.subject.name}</td>
                          <td className="py-2 pr-3">{subject.marks_obtained ?? "—"} / {subject.max_marks}</td>
                          <td className="py-2">{subject.passed === null ? "—" : subject.passed ? "Pass" : "Below pass mark"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </article>
            ))}
            {!results.length && !loading && <EmptyState>No results have been published yet.</EmptyState>}
          </div>
        </section>

        <section className="rounded-2xl border border-stone-200 bg-white p-5 sm:p-6">
          <h2 className="text-lg font-bold text-stone-900">School notices</h2>
          <div className="mt-4 divide-y divide-stone-100">
            {notices.map((notice) => (
              <article className="py-4" key={notice.id}>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h3 className="font-semibold text-stone-900">{notice.title}</h3>
                    <p className="mt-1 whitespace-pre-wrap text-sm leading-6 text-stone-600">{notice.body}</p>
                    <p className="mt-2 text-xs text-stone-400">{new Date(notice.created_at).toLocaleString()}</p>
                  </div>
                  {!notice.read_at && (
                    <button className="shrink-0 text-xs font-semibold text-red-800 hover:underline disabled:opacity-50" disabled={busyNotification === notice.id} onClick={() => void markRead(notice.id)} type="button">
                      Mark read
                    </button>
                  )}
                </div>
              </article>
            ))}
            {!notices.length && !loading && <EmptyState>No school notices are available.</EmptyState>}
          </div>
        </section>
      </div>
    </div>
  );
}

function StatusBadge({ value }: { value: string }) {
  const tone =
    value === "PRESENT"
      ? "bg-emerald-50 text-emerald-800"
      : value === "ABSENT"
        ? "bg-red-50 text-red-800"
        : "bg-amber-50 text-amber-900";
  return <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${tone}`}>{value}</span>;
}

function EmptyState({ children }: { children: React.ReactNode }) {
  return <p className="py-4 text-sm text-stone-500">{children}</p>;
}
