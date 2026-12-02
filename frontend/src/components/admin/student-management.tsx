"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { useSession } from "@/components/auth/session-provider";

type Student = {
  id: string;
  admission_number: string;
  first_name: string;
  last_name: string;
  date_of_birth: string;
  gender: string | null;
  admission_date: string;
  status: "ACTIVE" | "INACTIVE" | "GRADUATED" | "TRANSFERRED";
  enrollments: Enrollment[];
};
type Parent = {
  id: string;
  user_id: string;
  occupation: string | null;
  address: string | null;
  user: { name: string; email: string };
};
type UserCandidate = { id: string; name: string; email: string };
type Enrollment = {
  id: string;
  student_id: string;
  academic_year_id: string;
  class_id: string;
  section_id: string;
  roll_number: string;
  status: "ACTIVE" | "COMPLETED" | "WITHDRAWN" | "TRANSFERRED";
  academic_year: { name: string };
  school_class: { name: string };
  section: { name: string };
};
type SchoolClass = { id: string; name: string; is_active: boolean };
type Section = { id: string; class_id: string; name: string; is_active: boolean };
type AcademicYear = { id: string; name: string; is_current: boolean };
type Guardian = {
  id: string;
  parent_id: string;
  relationship: string;
  is_primary: boolean;
  can_pay_fees: boolean;
  parent: Parent;
};
type Tab = "students" | "parents" | "enrollments";

const fieldClass =
  "mt-1.5 w-full rounded-xl border border-stone-300 bg-white px-3.5 py-3 text-sm text-stone-900 outline-none focus:border-red-800 focus:ring-4 focus:ring-red-800/10";
const labelClass = "block text-sm font-semibold text-stone-700";
const tabs: { value: Tab; label: string }[] = [
  { value: "students", label: "Students and guardians" },
  { value: "parents", label: "Parent profiles" },
  { value: "enrollments", label: "Enrollments" },
];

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

export function StudentManagement() {
  const { user, apiFetch } = useSession();
  const isSuperAdmin = user?.role === "SUPER_ADMIN";
  const [tab, setTab] = useState<Tab>("students");
  const [students, setStudents] = useState<Student[]>([]);
  const [parents, setParents] = useState<Parent[]>([]);
  const [parentCandidates, setParentCandidates] = useState<UserCandidate[]>([]);
  const [studentCandidates, setStudentCandidates] = useState<UserCandidate[]>([]);
  const [years, setYears] = useState<AcademicYear[]>([]);
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [sections, setSections] = useState<Section[]>([]);
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [guardians, setGuardians] = useState<Guardian[]>([]);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [studentId, setStudentId] = useState("");
  const [editingStudentId, setEditingStudentId] = useState("");
  const [admissionNumber, setAdmissionNumber] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [admissionDate, setAdmissionDate] = useState("");
  const [gender, setGender] = useState("");
  const [studentStatus, setStudentStatus] = useState<Student["status"]>("ACTIVE");
  const [studentUserId, setStudentUserId] = useState("");
  const [parentUserId, setParentUserId] = useState("");
  const [occupation, setOccupation] = useState("");
  const [address, setAddress] = useState("");
  const [editingParentId, setEditingParentId] = useState("");
  const [selectedParentId, setSelectedParentId] = useState("");
  const [relationship, setRelationship] = useState("Parent");
  const [isPrimary, setIsPrimary] = useState(false);
  const [canPayFees, setCanPayFees] = useState(false);
  const [yearId, setYearId] = useState("");
  const [classId, setClassId] = useState("");
  const [sectionId, setSectionId] = useState("");
  const [rollNumber, setRollNumber] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [responses, candidateResponses] = await Promise.all([
          Promise.all([
          apiFetch("/students?limit=100"),
          apiFetch("/parents?limit=100"),
          apiFetch("/academic-years"),
          apiFetch("/classes?include_inactive=true"),
          apiFetch("/sections?include_inactive=true"),
          apiFetch("/enrollments?limit=100"),
          ]),
          isSuperAdmin
            ? Promise.all([
                apiFetch("/users/profile-candidates?role=PARENT"),
                apiFetch("/users/profile-candidates?role=STUDENT"),
              ])
            : Promise.resolve([] as Response[]),
        ]);
        const failed = [...responses, ...candidateResponses].find((response) => !response.ok);
        if (failed) throw await responseError(failed);
        const [studentRows, parentRows, yearRows, classRows, sectionRows, enrollmentRows] =
          await Promise.all(responses.map((response) => response.json())) as [
            Student[],
            Parent[],
            AcademicYear[],
            SchoolClass[],
            Section[],
            Enrollment[],
          ];
        const [parentUsers, studentUsers] = isSuperAdmin
          ? (await Promise.all(candidateResponses.map((response) => response.json()))) as [
              UserCandidate[],
              UserCandidate[],
            ]
          : [[], []];
        if (!active) return;
        setStudents(studentRows);
        setParents(parentRows);
        setParentCandidates(parentUsers);
        setStudentCandidates(studentUsers);
        setYears(yearRows);
        setClasses(classRows);
        setSections(sectionRows);
        setEnrollments(enrollmentRows);
        setYearId((current) => current || yearRows.find((year) => year.is_current)?.id || "");
        setClassId((current) => current || classRows.find((item) => item.is_active)?.id || "");
        setError("");
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : "Unable to load records.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [apiFetch, isSuperAdmin, refresh]);

  useEffect(() => {
    let active = true;
    async function loadGuardians() {
      if (!studentId) {
        setGuardians([]);
        return;
      }
      try {
        const response = await apiFetch(`/students/${studentId}/guardians`);
        if (!response.ok) throw await responseError(response);
        const result = (await response.json()) as Guardian[];
        if (active) setGuardians(result);
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : "Unable to load guardians.");
      }
    }
    void loadGuardians();
    return () => {
      active = false;
    };
  }, [apiFetch, studentId, refresh]);

  function resetStudentForm() {
    setEditingStudentId("");
    setAdmissionNumber("");
    setFirstName("");
    setLastName("");
    setBirthDate("");
    setAdmissionDate("");
    setGender("");
    setStudentStatus("ACTIVE");
    setStudentUserId("");
    setError("");
  }

  function editStudent(student: Student) {
    setEditingStudentId(student.id);
    setAdmissionNumber(student.admission_number);
    setFirstName(student.first_name);
    setLastName(student.last_name);
    setBirthDate(student.date_of_birth);
    setAdmissionDate(student.admission_date);
    setGender(student.gender ?? "");
    setStudentStatus(student.status);
    setStudentUserId("");
    setError("");
    setNotice("");
  }

  async function saveStudent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const payload = {
        admission_number: admissionNumber.trim(),
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        date_of_birth: birthDate,
        admission_date: admissionDate,
        gender: gender.trim() || null,
        ...(editingStudentId ? { status: studentStatus } : {}),
        ...(!editingStudentId && studentUserId.trim() ? { user_id: studentUserId.trim() } : {}),
      };
      const response = await apiFetch(
        editingStudentId ? `/students/${editingStudentId}` : "/students",
        {
          method: editingStudentId ? "PATCH" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        },
      );
      if (!response.ok) throw await responseError(response);
      setNotice(editingStudentId ? "Student profile updated." : "Student profile created.");
      resetStudentForm();
      setLoading(true);
      setRefresh((value) => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save student.");
    } finally {
      setSaving(false);
    }
  }

  async function archiveStudent(student: Student) {
    if (!window.confirm(`Archive ${student.first_name} ${student.last_name}?`)) return;
    setError("");
    try {
      const response = await apiFetch(`/students/${student.id}`, { method: "DELETE" });
      if (!response.ok) throw await responseError(response);
      setNotice("Student archived. Historical records were retained.");
      setLoading(true);
      setRefresh((value) => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to archive student.");
    }
  }

  async function saveParent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch(
        editingParentId ? `/parents/${editingParentId}` : "/parents",
        {
          method: editingParentId ? "PUT" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(
            editingParentId
              ? { occupation: occupation.trim() || null, address: address.trim() || null }
              : {
                  user_id: parentUserId.trim(),
                  occupation: occupation.trim() || null,
                  address: address.trim() || null,
                },
          ),
        },
      );
      if (!response.ok) throw await responseError(response);
      setNotice(editingParentId ? "Parent profile updated." : "Parent profile created.");
      setEditingParentId("");
      setParentUserId("");
      setOccupation("");
      setAddress("");
      setLoading(true);
      setRefresh((value) => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save parent.");
    } finally {
      setSaving(false);
    }
  }

  async function linkGuardian(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!studentId) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch(`/students/${studentId}/guardians`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          parent_id: selectedParentId,
          relationship: relationship.trim(),
          is_primary: isPrimary,
          can_pay_fees: canPayFees,
        }),
      });
      if (!response.ok) throw await responseError(response);
      setNotice("Guardian linked to the student.");
      setRelationship("Parent");
      setIsPrimary(false);
      setCanPayFees(false);
      setRefresh((value) => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to link guardian.");
    } finally {
      setSaving(false);
    }
  }

  async function endGuardian(guardian: Guardian) {
    if (!studentId || !window.confirm(`Remove ${guardian.parent.user.name} as a guardian?`)) return;
    setError("");
    try {
      const response = await apiFetch(
        `/students/${studentId}/guardians/${guardian.id}`,
        { method: "DELETE" },
      );
      if (!response.ok) throw await responseError(response);
      setNotice("Guardian link ended; its history was retained.");
      setRefresh((value) => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to end guardian link.");
    }
  }

  async function createEnrollment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch("/enrollments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          student_id: studentId,
          academic_year_id: yearId,
          class_id: classId,
          section_id: sectionId,
          roll_number: rollNumber.trim(),
        }),
      });
      if (!response.ok) throw await responseError(response);
      setNotice("Student enrolled successfully.");
      setRollNumber("");
      setLoading(true);
      setRefresh((value) => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to create enrollment.");
    } finally {
      setSaving(false);
    }
  }

  async function setEnrollmentStatus(enrollment: Enrollment, status: Enrollment["status"]) {
    setError("");
    try {
      const response = await apiFetch(`/enrollments/${enrollment.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      if (!response.ok) throw await responseError(response);
      setNotice(`Enrollment status changed to ${status}.`);
      setLoading(true);
      setRefresh((value) => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to update enrollment.");
    }
  }

  if (user?.role !== "SUPER_ADMIN" && user?.role !== "ADMIN") {
    return <p className="rounded-2xl border border-red-200 bg-white p-6 text-sm text-stone-700">Student, parent, and enrollment administration is restricted to school administrators.</p>;
  }

  return (
    <section className="space-y-6">
      <header className="rounded-3xl bg-red-950 px-6 py-7 text-white sm:px-8">
        <p className="text-xs font-bold uppercase tracking-[0.2em] text-amber-300">School records</p>
        <h1 className="mt-3 text-3xl font-bold">Students and families</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-red-100/80">
          Maintain student and parent profiles, guardian permissions, and academic-year enrollments.
          Create login accounts in <Link className="font-semibold underline" href="/dashboard/users">User accounts</Link> first.
        </p>
      </header>

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="School record areas">
        {tabs.map((item) => (
          <button
            aria-selected={tab === item.value}
            className={`rounded-full px-4 py-2.5 text-sm font-semibold ${tab === item.value ? "bg-red-900 text-white" : "border border-stone-300 bg-white text-stone-700"}`}
            key={item.value}
            onClick={() => { setTab(item.value); setError(""); setNotice(""); }}
            role="tab"
            type="button"
          >
            {item.label}
          </button>
        ))}
      </div>

      {(error || notice) && (
        <p className={`rounded-xl border px-4 py-3 text-sm ${error ? "border-red-200 bg-red-50 text-red-800" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`} role={error ? "alert" : "status"}>
          {error || notice}
        </p>
      )}

      {tab === "students" && (
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)]">
          <section className="rounded-3xl border border-stone-200 bg-white p-5 sm:p-7">
            {(isSuperAdmin || editingStudentId) ? (
            <>
            <h2 className="text-xl font-bold">{editingStudentId ? "Edit student" : "Create student"}</h2>
            <form className="mt-5 space-y-4" onSubmit={saveStudent}>
              <label className={labelClass}>Admission number<input className={fieldClass} maxLength={64} required value={admissionNumber} onChange={(e) => setAdmissionNumber(e.target.value)} /></label>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className={labelClass}>First name<input className={fieldClass} maxLength={80} required value={firstName} onChange={(e) => setFirstName(e.target.value)} /></label>
                <label className={labelClass}>Last name<input className={fieldClass} maxLength={80} required value={lastName} onChange={(e) => setLastName(e.target.value)} /></label>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className={labelClass}>Date of birth<input className={fieldClass} type="date" required value={birthDate} onChange={(e) => setBirthDate(e.target.value)} /></label>
                <label className={labelClass}>Admission date<input className={fieldClass} type="date" required value={admissionDate} onChange={(e) => setAdmissionDate(e.target.value)} /></label>
              </div>
              <label className={labelClass}>Gender · optional<input className={fieldClass} maxLength={24} value={gender} onChange={(e) => setGender(e.target.value)} /></label>
              {!editingStudentId && <label className={labelClass}>Student login · optional<select className={fieldClass} value={studentUserId} onChange={(e) => setStudentUserId(e.target.value)}><option value="">Create profile without login</option>{studentCandidates.map((candidate) => <option key={candidate.id} value={candidate.id}>{candidate.name} · {candidate.email}</option>)}</select></label>}
              {editingStudentId && <label className={labelClass}>Status<select className={fieldClass} value={studentStatus} onChange={(e) => setStudentStatus(e.target.value as Student["status"])}>{["ACTIVE", "INACTIVE", "GRADUATED", "TRANSFERRED"].map((value) => <option key={value}>{value}</option>)}</select></label>}
              <div className="flex gap-2">
                <button className="flex-1 rounded-xl bg-red-900 px-4 py-3 text-sm font-bold text-white disabled:opacity-60" disabled={saving} type="submit">{saving ? "Saving…" : editingStudentId ? "Save student" : "Create student"}</button>
                {editingStudentId && <button className="rounded-xl border border-stone-300 px-4 text-sm" onClick={resetStudentForm} type="button">Cancel</button>}
              </div>
            </form>
            </>
            ) : (
              <p className="text-sm leading-6 text-stone-600">
                Student profiles can only be created by a super administrator.
              </p>
            )}

            <div className="mt-8 border-t border-stone-100 pt-6">
              <h3 className="font-bold">Link a guardian</h3>
              <p className="mt-1 text-xs leading-5 text-stone-500">The payment permission is enforced by the backend and can be changed by ending the link and creating a new one.</p>
              {isSuperAdmin ? (
              <form className="mt-4 space-y-3" onSubmit={linkGuardian}>
                <label className={labelClass}>Student<select className={fieldClass} required value={studentId} onChange={(e) => setStudentId(e.target.value)}><option value="">Choose student</option>{students.map((item) => <option key={item.id} value={item.id}>{item.admission_number} · {item.first_name} {item.last_name}</option>)}</select></label>
                <label className={labelClass}>Parent profile<select className={fieldClass} required value={selectedParentId} onChange={(e) => setSelectedParentId(e.target.value)}><option value="">Choose parent</option>{parents.map((item) => <option key={item.id} value={item.id}>{item.user.name} · {item.user.email}</option>)}</select></label>
                <label className={labelClass}>Relationship<input className={fieldClass} maxLength={40} required value={relationship} onChange={(e) => setRelationship(e.target.value)} /></label>
                <label className="flex items-center gap-2 text-sm text-stone-700"><input checked={isPrimary} onChange={(e) => setIsPrimary(e.target.checked)} type="checkbox" />Primary guardian</label>
                <label className="flex items-center gap-2 text-sm text-stone-700"><input checked={canPayFees} onChange={(e) => setCanPayFees(e.target.checked)} type="checkbox" />May pay fees</label>
                <button className="w-full rounded-xl border border-red-900 px-4 py-3 text-sm font-bold text-red-900 disabled:opacity-60" disabled={saving || !studentId || !parents.length} type="submit">Link guardian</button>
              </form>
              ) : (
                <p className="mt-3 text-sm text-stone-600">
                  Guardian links can only be created by a super administrator.
                </p>
              )}
              {studentId && <ul className="mt-4 divide-y divide-stone-100">{guardians.map((guardian) => <li className="flex items-center justify-between gap-3 py-3 text-sm" key={guardian.id}><span>{guardian.parent.user.name} · {guardian.relationship}<small className="block text-xs text-stone-500">{guardian.is_primary ? "Primary" : "Guardian"} · {guardian.can_pay_fees ? "Can pay fees" : "Cannot pay fees"}</small></span><button className="text-xs font-semibold text-red-800 underline" onClick={() => void endGuardian(guardian)} type="button">End link</button></li>)}{!guardians.length && <li className="py-3 text-xs text-stone-500">No active guardians linked.</li>}</ul>}
            </div>
          </section>
          <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white">
            <div className="border-b border-stone-100 px-5 py-5"><h2 className="text-xl font-bold">Student directory</h2><p className="mt-1 text-xs text-stone-500">Showing up to 100 records</p></div>
            {loading ? <p className="p-6 text-sm text-stone-500">Loading students…</p> : <ul className="divide-y divide-stone-100">{students.map((student) => <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-4" key={student.id}><div><p className="font-semibold text-stone-900">{student.first_name} {student.last_name}</p><p className="mt-1 text-xs text-stone-500">{student.admission_number} · {student.status}</p><p className="mt-1 text-xs text-stone-500">{student.enrollments.map((item) => `${item.academic_year.name}: ${item.school_class.name}-${item.section.name}`).join(" · ") || "No enrollment"}</p></div><div className="flex gap-3"><button className="text-xs font-semibold text-red-900 underline" onClick={() => editStudent(student)} type="button">Edit</button>{student.status === "ACTIVE" && <button className="text-xs font-semibold text-stone-600 underline" onClick={() => void archiveStudent(student)} type="button">Archive</button>}</div></li>)}{!students.length && <li className="p-6 text-sm text-stone-500">No students found.</li>}</ul>}
          </section>
        </div>
      )}

      {tab === "parents" && (
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
          <section className="rounded-3xl border border-stone-200 bg-white p-5 sm:p-7">
            {(isSuperAdmin || editingParentId) ? (
            <>
            <h2 className="text-xl font-bold">{editingParentId ? "Edit parent profile" : "Create parent profile"}</h2>
            <p className="mt-1 text-sm leading-6 text-stone-500">Create the PARENT login in <Link className="font-semibold text-red-900 underline" href="/dashboard/users">User accounts</Link> first. Only active accounts without a parent profile are listed.</p>
            <form className="mt-5 space-y-4" onSubmit={saveParent}>
              {!editingParentId && <label className={labelClass}>Parent login<select className={fieldClass} required value={parentUserId} onChange={(e) => setParentUserId(e.target.value)}><option value="">Choose account</option>{parentCandidates.map((candidate) => <option key={candidate.id} value={candidate.id}>{candidate.name} · {candidate.email}</option>)}</select></label>}
              <label className={labelClass}>Occupation · optional<input className={fieldClass} maxLength={120} value={occupation} onChange={(e) => setOccupation(e.target.value)} /></label>
              <label className={labelClass}>Address · optional<textarea className={`${fieldClass} min-h-24`} maxLength={500} value={address} onChange={(e) => setAddress(e.target.value)} /></label>
              <div className="flex gap-2"><button className="flex-1 rounded-xl bg-red-900 px-4 py-3 text-sm font-bold text-white disabled:opacity-60" disabled={saving} type="submit">{saving ? "Saving…" : editingParentId ? "Save parent" : "Create parent profile"}</button>{editingParentId && <button className="rounded-xl border border-stone-300 px-4" onClick={() => { setEditingParentId(""); setParentUserId(""); setOccupation(""); setAddress(""); }} type="button">Cancel</button>}</div>
            </form>
            </>
            ) : (
              <p className="text-sm leading-6 text-stone-600">
                Parent profiles can only be created by a super administrator.
              </p>
            )}
          </section>
          <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white">
            <div className="border-b border-stone-100 px-5 py-5"><h2 className="text-xl font-bold">Parent directory</h2></div>
            {loading ? <p className="p-6 text-sm text-stone-500">Loading parents…</p> : <ul className="divide-y divide-stone-100">{parents.map((parent) => <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-4" key={parent.id}><div><p className="font-semibold">{parent.user.name}</p><p className="text-xs text-stone-500">{parent.user.email} · {parent.occupation || "Occupation not set"}</p><p className="mt-1 break-all font-mono text-[11px] text-stone-400">Profile {parent.id} · Account {parent.user_id}</p></div><button className="text-xs font-semibold text-red-900 underline" onClick={() => { setEditingParentId(parent.id); setOccupation(parent.occupation ?? ""); setAddress(parent.address ?? ""); setParentUserId(parent.user_id); }} type="button">Edit</button></li>)}{!parents.length && <li className="p-6 text-sm text-stone-500">No parent profiles found.</li>}</ul>}
          </section>
        </div>
      )}

      {tab === "enrollments" && (
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,0.75fr)_minmax(0,1.25fr)]">
          <section className="rounded-3xl border border-stone-200 bg-white p-5 sm:p-7">
            <h2 className="text-xl font-bold">Enroll student</h2>
            <form className="mt-5 space-y-4" onSubmit={createEnrollment}>
              <label className={labelClass}>Student<select className={fieldClass} required value={studentId} onChange={(e) => setStudentId(e.target.value)}><option value="">Choose student</option>{students.filter((item) => item.status === "ACTIVE").map((item) => <option key={item.id} value={item.id}>{item.admission_number} · {item.first_name} {item.last_name}</option>)}</select></label>
              <label className={labelClass}>Academic year<select className={fieldClass} required value={yearId} onChange={(e) => setYearId(e.target.value)}><option value="">Choose year</option>{years.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
              <label className={labelClass}>Class<select className={fieldClass} required value={classId} onChange={(e) => { setClassId(e.target.value); setSectionId(""); }}><option value="">Choose class</option>{classes.filter((item) => item.is_active).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
              <label className={labelClass}>Section<select className={fieldClass} required value={sectionId} onChange={(e) => setSectionId(e.target.value)}><option value="">Choose section</option>{sections.filter((item) => item.is_active && item.class_id === classId).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
              <label className={labelClass}>Roll number<input className={fieldClass} maxLength={32} required value={rollNumber} onChange={(e) => setRollNumber(e.target.value)} /></label>
              <button className="w-full rounded-xl bg-red-900 px-4 py-3 text-sm font-bold text-white disabled:opacity-60" disabled={saving} type="submit">Create enrollment</button>
            </form>
          </section>
          <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white">
            <div className="border-b border-stone-100 px-5 py-5"><h2 className="text-xl font-bold">Enrollment history</h2><p className="mt-1 text-xs text-stone-500">Changing status preserves the enrollment record.</p></div>
            {loading ? <p className="p-6 text-sm text-stone-500">Loading enrollments…</p> : <ul className="divide-y divide-stone-100">{enrollments.map((item) => { const student = students.find((row) => row.id === item.student_id); return <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-4" key={item.id}><div><p className="font-semibold">{student ? `${student.first_name} ${student.last_name}` : item.student_id}</p><p className="text-xs text-stone-500">{item.academic_year.name} · {item.school_class.name}-{item.section.name} · Roll {item.roll_number}</p></div><select aria-label="Enrollment status" className="rounded-lg border border-stone-300 px-2 py-2 text-xs" value={item.status} onChange={(e) => void setEnrollmentStatus(item, e.target.value as Enrollment["status"])}>{["ACTIVE", "COMPLETED", "WITHDRAWN", "TRANSFERRED"].map((status) => <option key={status}>{status}</option>)}</select></li>; })}{!enrollments.length && <li className="p-6 text-sm text-stone-500">No enrollments found.</li>}</ul>}
          </section>
        </div>
      )}
    </section>
  );
}
