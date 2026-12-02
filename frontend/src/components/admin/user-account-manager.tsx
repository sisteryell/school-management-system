"use client";

import { useEffect, useState, type FormEvent } from "react";

import { useSession } from "@/components/auth/session-provider";

type UserRole =
  | "SUPER_ADMIN"
  | "ADMIN"
  | "ACCOUNTANT"
  | "TEACHER"
  | "PARENT"
  | "STUDENT";

type UserAccount = {
  id: string;
  name: string;
  email: string;
  phone: string | null;
  role: UserRole;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
};

const pageSize = 25;

const roleOptions: { value: UserRole; label: string }[] = [
  { value: "SUPER_ADMIN", label: "Super admin" },
  { value: "ADMIN", label: "Administrator" },
  { value: "ACCOUNTANT", label: "Accountant" },
  { value: "TEACHER", label: "Teacher" },
  { value: "PARENT", label: "Parent" },
  { value: "STUDENT", label: "Student" },
];

const fieldClass =
  "mt-1.5 w-full rounded-xl border border-stone-300 bg-white px-3.5 py-3 text-sm text-stone-900 outline-none transition placeholder:text-stone-400 focus:border-red-800 focus:ring-4 focus:ring-red-800/10";
const labelClass = "block text-sm font-semibold text-stone-700";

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

function roleLabel(role: UserRole): string {
  return roleOptions.find((option) => option.value === role)?.label ?? role;
}

export function UserAccountManager() {
  const { user, apiFetch } = useSession();
  const [accounts, setAccounts] = useState<UserAccount[]>([]);
  const [search, setSearch] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [offset, setOffset] = useState(0);
  const [reload, setReload] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [formError, setFormError] = useState("");
  const [rowErrors, setRowErrors] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("ADMIN");
  const [roleEdits, setRoleEdits] = useState<Record<string, UserRole>>({});
  const [updatingAccountId, setUpdatingAccountId] = useState<string | null>(null);

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      setOffset(0);
      setSearchTerm(search.trim());
    }, 250);
    return () => window.clearTimeout(timeout);
  }, [search]);

  useEffect(() => {
    let active = true;

    async function loadAccounts() {
      try {
        const params = new URLSearchParams({
          limit: String(pageSize),
          offset: String(offset),
        });
        if (searchTerm) params.set("search", searchTerm);
        const response = await apiFetch(`/users?${params.toString()}`);
        if (!response.ok) throw await responseError(response);
        const result = (await response.json()) as UserAccount[];
        if (active) {
          setAccounts(result);
          setLoadError("");
        }
      } catch (reason) {
        if (active) {
          setLoadError(
            reason instanceof Error ? reason.message : "Unable to load user accounts.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void loadAccounts();
    return () => {
      active = false;
    };
  }, [apiFetch, offset, reload, searchTerm]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setFormError("");
    setNotice("");

    try {
      const response = await apiFetch("/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          email: email.trim().toLowerCase(),
          phone: phone.trim() || null,
          password,
          role,
        }),
      });
      if (!response.ok) throw await responseError(response);

      const created = (await response.json()) as UserAccount;
      setName("");
      setEmail("");
      setPhone("");
      setPassword("");
      setNotice(`${created.name} was added as ${roleLabel(created.role)}.`);
      if (offset === 0) {
        setAccounts((current) => [created, ...current].slice(0, pageSize));
      } else {
        setLoading(true);
        setOffset(0);
      }
    } catch (reason) {
      setFormError(
        reason instanceof Error ? reason.message : "Unable to create the account.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function updateRole(account: UserAccount) {
    const nextRole = roleEdits[account.id] ?? account.role;
    if (nextRole === account.role) return;
    if (account.id === user?.id && nextRole !== "SUPER_ADMIN") {
      setRowErrors((current) => ({
        ...current,
        [account.id]: "You cannot remove your own super-admin role.",
      }));
      return;
    }

    setUpdatingAccountId(account.id);
    setRowErrors((current) => ({ ...current, [account.id]: "" }));
    try {
      const response = await apiFetch(`/users/${account.id}/role`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role: nextRole }),
      });
      if (!response.ok) throw await responseError(response);
      const updated = (await response.json()) as UserAccount;
      setAccounts((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setRoleEdits((current) => ({ ...current, [updated.id]: updated.role }));
    } catch (reason) {
      setRowErrors((current) => ({
        ...current,
        [account.id]:
          reason instanceof Error ? reason.message : "Unable to update account role.",
      }));
    } finally {
      setUpdatingAccountId(null);
    }
  }

  async function toggleAccountStatus(account: UserAccount) {
    const nextStatus = !account.is_active;
    if (account.id === user?.id && !nextStatus) {
      setRowErrors((current) => ({
        ...current,
        [account.id]: "You cannot deactivate your own account.",
      }));
      return;
    }
    if (
      !nextStatus &&
      !window.confirm(`Deactivate ${account.name}'s account? They will lose access.`)
    ) {
      return;
    }

    setUpdatingAccountId(account.id);
    setRowErrors((current) => ({ ...current, [account.id]: "" }));
    try {
      const response = await apiFetch(`/users/${account.id}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: nextStatus }),
      });
      if (!response.ok) throw await responseError(response);
      const updated = (await response.json()) as UserAccount;
      setAccounts((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
    } catch (reason) {
      setRowErrors((current) => ({
        ...current,
        [account.id]:
          reason instanceof Error ? reason.message : "Unable to update account status.",
      }));
    } finally {
      setUpdatingAccountId(null);
    }
  }

  if (user?.role !== "SUPER_ADMIN") {
    return (
      <section className="rounded-3xl border border-red-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">
          Restricted area
        </p>
        <h1 className="mt-3 text-2xl font-bold text-stone-900">Account management</h1>
        <p className="mt-2 text-sm leading-6 text-stone-600">
          Only a super administrator can view or create school accounts.
        </p>
      </section>
    );
  }

  return (
    <section className="space-y-7">
      <header className="rounded-3xl bg-red-950 px-6 py-7 text-white shadow-sm sm:px-8">
        <p className="text-xs font-bold uppercase tracking-[0.22em] text-amber-300">
          Super-admin tools
        </p>
        <h1 className="mt-3 text-3xl font-bold tracking-tight">User accounts</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-red-100/80">
          Create a secure sign-in for a school administrator, accountant, teacher,
          parent, or student.
        </p>
        <p className="mt-3 text-xs leading-5 text-red-100/70">
          You cannot remove your own super-admin access, and at least one active
          super-admin account must remain.
        </p>
      </header>

      <div className="grid items-start gap-6 xl:grid-cols-2">
        <section className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-7">
          <div className="mb-6">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-red-800">
              New account
            </p>
            <h2 className="mt-2 text-xl font-bold text-stone-900">Add a user</h2>
            <p className="mt-1 text-sm leading-6 text-stone-600">
              Use a temporary password of at least 8 characters and share it with
              the user through a secure channel.
            </p>
          </div>

          <form className="space-y-4" onSubmit={handleSubmit}>
            <label className={labelClass}>
              Full name
              <input
                autoComplete="name"
                className={fieldClass}
                maxLength={160}
                onChange={(event) => setName(event.target.value)}
                required
                value={name}
              />
            </label>

            <label className={labelClass}>
              Email address
              <input
                autoComplete="email"
                className={fieldClass}
                maxLength={320}
                onChange={(event) => setEmail(event.target.value)}
                required
                type="email"
                value={email}
              />
            </label>

            <label className={labelClass}>
              Phone <span className="font-normal text-stone-500">· optional</span>
              <input
                autoComplete="tel"
                className={fieldClass}
                maxLength={32}
                onChange={(event) => setPhone(event.target.value)}
                type="tel"
                value={phone}
              />
            </label>

            <label className={labelClass}>
              Account role
              <select
                className={fieldClass}
                onChange={(event) => setRole(event.target.value as UserRole)}
                value={role}
              >
                {roleOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>

            <label className={labelClass}>
              Temporary password
              <input
                autoComplete="new-password"
                className={fieldClass}
                maxLength={128}
                minLength={8}
                onChange={(event) => setPassword(event.target.value)}
                required
                type="password"
                value={password}
              />
              <span className="mt-1 block text-xs font-normal text-stone-500">
                8–128 characters. Do not reuse another account&apos;s password.
              </span>
            </label>

            {formError && (
              <p
                aria-live="polite"
                className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
                role="alert"
              >
                {formError}
              </p>
            )}
            {notice && (
              <p
                aria-live="polite"
                className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
                role="status"
              >
                {notice}
              </p>
            )}

            <button
              className="w-full rounded-xl bg-red-900 px-4 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-red-950 focus:outline-none focus:ring-4 focus:ring-red-900/20 disabled:cursor-not-allowed disabled:opacity-60"
              disabled={saving}
              type="submit"
            >
              {saving ? "Creating account…" : "Create account"}
            </button>
          </form>
        </section>

        <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white shadow-sm">
          <div className="flex flex-wrap items-end justify-between gap-3 border-b border-stone-100 px-5 py-5 sm:px-7">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-red-800">
                Directory
              </p>
              <h2 className="mt-2 text-xl font-bold text-stone-900">School accounts</h2>
            </div>
            <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-900">
              {loading ? "Loading" : `${accounts.length} on this page`}
            </span>
          </div>

          <div className="border-b border-stone-100 px-5 py-4 sm:px-7">
            <label className={labelClass} htmlFor="account-search">
              Search accounts
            </label>
            <input
              autoComplete="off"
              className={fieldClass}
              id="account-search"
              onChange={(event) => {
                setSearch(event.target.value);
                setLoading(true);
              }}
              placeholder="Search by name, email, or phone"
              type="search"
              value={search}
            />
          </div>

          {loadError && (
            <div className="m-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 sm:m-7">
              <p>{loadError}</p>
              <button
                className="mt-2 font-semibold underline underline-offset-2"
                onClick={() => {
                  setLoading(true);
                  setReload((current) => current + 1);
                }}
                type="button"
              >
                Try again
              </button>
            </div>
          )}

          {loading && !accounts.length ? (
            <p className="px-5 py-10 text-sm text-stone-500 sm:px-7" role="status">
              Loading accounts…
            </p>
          ) : !accounts.length && !loadError ? (
            <p className="px-5 py-10 text-sm text-stone-500 sm:px-7">
              {searchTerm ? "No accounts match your search." : "No accounts were found on this page."}
            </p>
          ) : (
            <ul className="max-h-[45vh] divide-y divide-stone-100 overflow-y-auto">
              {accounts.map((account) => (
                <li className="px-5 py-5 sm:px-7" key={account.id}>
                  <div className="flex items-start gap-3">
                    <span
                      aria-hidden="true"
                      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-red-50 text-sm font-bold text-red-900"
                    >
                      {account.name.trim().slice(0, 1).toUpperCase()}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-stone-900">
                        {account.name}
                      </p>
                      <p className="mt-1 break-all text-sm text-stone-600">{account.email}</p>
                      <p className="mt-1 break-all font-mono text-[10px] text-stone-400">
                        Account ID: {account.id}
                      </p>
                      {account.phone && (
                        <p className="mt-0.5 text-xs text-stone-500">{account.phone}</p>
                      )}
                    </div>
                    <span
                      className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${
                        account.is_active
                          ? "bg-emerald-50 text-emerald-800"
                          : "bg-stone-100 text-stone-600"
                      }`}
                    >
                      {account.is_active ? "Active" : "Inactive"}
                    </span>
                  </div>

                  <div className="mt-4 flex flex-wrap items-end gap-2">
                    <label className="min-w-44 flex-1 text-xs font-semibold text-stone-600">
                      Role
                      <select
                        className={`${fieldClass} mt-1 py-2.5`}
                        disabled={updatingAccountId === account.id}
                        onChange={(event) =>
                          setRoleEdits((current) => ({
                            ...current,
                            [account.id]: event.target.value as UserRole,
                          }))
                        }
                        value={roleEdits[account.id] ?? account.role}
                      >
                        {roleOptions.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <button
                      className="rounded-xl border border-stone-300 px-3 py-2.5 text-xs font-semibold text-stone-700 transition hover:border-red-800 hover:text-red-900 disabled:cursor-not-allowed disabled:opacity-50"
                      disabled={
                        updatingAccountId === account.id ||
                        (roleEdits[account.id] ?? account.role) === account.role
                      }
                      onClick={() => void updateRole(account)}
                      type="button"
                    >
                      {updatingAccountId === account.id ? "Saving…" : "Update role"}
                    </button>
                    <button
                      className={`rounded-xl px-3 py-2.5 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${
                        account.is_active
                          ? "border border-red-200 text-red-800 hover:bg-red-50"
                          : "bg-emerald-700 text-white hover:bg-emerald-800"
                      }`}
                      disabled={updatingAccountId === account.id || account.id === user.id}
                      onClick={() => void toggleAccountStatus(account)}
                      type="button"
                    >
                      {updatingAccountId === account.id
                        ? "Saving…"
                        : account.is_active
                          ? "Deactivate"
                          : "Activate"}
                    </button>
                  </div>
                  {rowErrors[account.id] && (
                    <p className="mt-2 text-xs leading-5 text-red-800" role="alert">
                      {rowErrors[account.id]}
                    </p>
                  )}
                  {account.id === user.id && (
                    <p className="mt-2 text-xs text-stone-500">This is your signed-in account.</p>
                  )}
                </li>
              ))}
            </ul>
          )}

          <div className="flex items-center justify-between border-t border-stone-100 px-5 py-4 sm:px-7">
            <p className="text-xs text-stone-500">
              {accounts.length
                ? `${searchTerm ? "Results" : "Accounts"} ${offset + 1}–${offset + accounts.length}`
                : searchTerm
                  ? "No matching accounts"
                  : "No accounts on this page"}
            </p>
            <div className="flex gap-2">
              <button
                className="rounded-lg border border-stone-300 px-3 py-2 text-xs font-semibold text-stone-700 transition hover:border-red-800 hover:text-red-900 disabled:cursor-not-allowed disabled:opacity-40"
                disabled={offset === 0 || loading}
                onClick={() => {
                  setLoading(true);
                  setOffset(Math.max(0, offset - pageSize));
                }}
                type="button"
              >
                Previous
              </button>
              <button
                className="rounded-lg border border-stone-300 px-3 py-2 text-xs font-semibold text-stone-700 transition hover:border-red-800 hover:text-red-900 disabled:cursor-not-allowed disabled:opacity-40"
                disabled={accounts.length < pageSize || loading}
                onClick={() => {
                  setLoading(true);
                  setOffset(offset + pageSize);
                }}
                type="button"
              >
                Next
              </button>
            </div>
          </div>
        </section>
      </div>
    </section>
  );
}
