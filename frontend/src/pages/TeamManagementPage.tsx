import React, { useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useApp } from "../context/AppContext";
import type { User } from "../types";

export const TeamManagementPage: React.FC = () => {
  const { user, clients } = useApp();
  const [users, setUsers] = useState<User[]>([]);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("preparer");
  const [selectedClientIds, setSelectedClientIds] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = async () => {
    const res = await apiRequest<User[]>("/users");
    setUsers(res);
  };

  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await apiRequest("/users", {
        method: "POST",
        body: JSON.stringify({
          email,
          full_name: fullName,
          password,
          role,
          client_ids: selectedClientIds,
        }),
      });
      setEmail("");
      setFullName("");
      setPassword("");
      setSelectedClientIds([]);
      setMessage("User created and client access assigned.");
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const toggleActive = async (u: User) => {
    try {
      await apiRequest(`/users/${u.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !u.is_active }),
      });
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-navy-900">Team & Permission Management</h1>
        <p className="text-xs text-slate-500">Manage Admin, Preparer, and Reviewer roles with explicit per-client isolation.</p>
      </div>

      {error && <div className="p-3 bg-red-50 border border-red-200 rounded text-xs text-red-700">{error}</div>}
      {message && <div className="p-3 bg-emerald-50 border border-emerald-200 rounded text-xs text-emerald-800">{message}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {user?.role === "admin" && (
          <form onSubmit={handleCreate} className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3 h-fit">
            <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-2">
              <UserPlus className="w-4 h-4 text-blue-600" /> Add Team Member
            </h2>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Full Name</label>
              <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Email</label>
              <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Initial Password (min 8 chars)</label>
              <input required minLength={8} type="password" value={password} onChange={(e) => setPassword(e.target.value)} className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Role</label>
              <select value={role} onChange={(e) => setRole(e.target.value)} className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs bg-white">
                <option value="preparer">Preparer (Upload & Reconcile)</option>
                <option value="reviewer">Reviewer (Approve Exceptions & Sign-off)</option>
                <option value="admin">Admin (Full Practice Access)</option>
              </select>
            </div>
            {role !== "admin" && (
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Assigned Clients (Isolation Scope)</label>
                <div className="max-h-32 overflow-y-auto border border-slate-200 rounded p-2 space-y-1 text-xs">
                  {clients.map((c) => (
                    <label key={c.id} className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={selectedClientIds.includes(c.id)}
                        onChange={(e) =>
                          setSelectedClientIds((prev) =>
                            e.target.checked ? [...prev, c.id] : prev.filter((id) => id !== c.id)
                          )
                        }
                      />
                      <span className="truncate">{c.legal_name}</span>
                    </label>
                  ))}
                </div>
              </div>
            )}
            <button type="submit" className="w-full bg-navy-900 hover:bg-navy-800 text-white text-xs font-semibold py-2 rounded-lg">
              Create User
            </button>
          </form>
        )}

        <div className={`${user?.role === "admin" ? "lg:col-span-2" : "lg:col-span-3"} bg-white border border-slate-200 rounded-xl shadow-sm overflow-x-auto`}>
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
              <tr>
                <th className="px-4 py-2.5 text-left">Name</th>
                <th className="px-3 py-2.5 text-left">Email</th>
                <th className="px-3 py-2.5 text-left">Role</th>
                <th className="px-3 py-2.5 text-left">Assigned Client IDs</th>
                <th className="px-3 py-2.5 text-left">Status</th>
                {user?.role === "admin" && <th className="px-3 py-2.5 text-right">Toggle</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-semibold text-navy-900">{u.full_name}</td>
                  <td className="px-3 py-2.5">{u.email}</td>
                  <td className="px-3 py-2.5"><StatusBadge value={u.role.toUpperCase()} /></td>
                  <td className="px-3 py-2.5 font-mono">{u.role === "admin" ? "ALL" : (u.client_ids || []).join(", ") || "None"}</td>
                  <td className="px-3 py-2.5"><StatusBadge value={u.is_active ? "ACTIVE" : "DISABLED"} /></td>
                  {user?.role === "admin" && (
                    <td className="px-3 py-2.5 text-right">
                      <button onClick={() => toggleActive(u)} className="text-blue-700 hover:underline">
                        {u.is_active ? "Disable" : "Enable"}
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
