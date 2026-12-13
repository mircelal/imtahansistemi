import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { useState } from "react";
import {
  fetchPushStatus,
  listPushCampaigns,
  sendBroadcast,
} from "../../api/notifications";
import Button from "../../components/ui/Button";
import PageHeader from "../../components/ui/PageHeader";

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Xəta baş verdi.";
}

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("az-AZ", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

const STATUS_LABEL: Record<string, string> = {
  pending: "Növbədə",
  sending: "Göndərilir",
  done: "Bitdi",
  failed: "Xəta",
};

export default function AdminNotificationsPage() {
  const qc = useQueryClient();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");

  const statusQ = useQuery({
    queryKey: ["admin-push-status"],
    queryFn: fetchPushStatus,
  });

  const listQ = useQuery({
    queryKey: ["admin-push-campaigns"],
    queryFn: listPushCampaigns,
    refetchInterval: 8000,
  });

  const sendMut = useMutation({
    mutationFn: () =>
      sendBroadcast({
        title: title.trim(),
        body: body.trim(),
        kind: "broadcast",
      }),
    onSuccess: async () => {
      setTitle("");
      setBody("");
      await qc.invalidateQueries({ queryKey: ["admin-push-campaigns"] });
      await qc.invalidateQueries({ queryKey: ["admin-push-status"] });
    },
  });

  const st = statusQ.data;
  const campaigns = listQ.data ?? [];

  return (
    <div className="page-container space-y-5">
      <PageHeader
        title="Push bildirişlər"
        subtitle="Bütün şagirdlərə elan göndərin. Tercihləri açıq olanlar FCM + in-app bildiriş alır."
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            label: "Push",
            value: st?.push_enabled ? "Aktiv" : "Sönülü",
            hint: st?.push_enabled ? "FCM göndərilir" : "Yalnız in-app inbox",
          },
          {
            label: "Credentials",
            value: st?.credentials_loaded ? "Yüklənib" : "Yoxdur",
            hint: st?.project_id || "FIREBASE_CREDENTIALS_PATH",
          },
          {
            label: "Aktiv cihaz",
            value: String(st?.active_devices ?? "—"),
            hint: "iOS + Android token",
          },
          {
            label: "Kampaniya",
            value: String(campaigns.length),
            hint: "Son göndərişlər",
          },
        ].map((s) => (
          <div
            key={s.label}
            className="rounded-2xl border border-slate-200/80 bg-white px-4 py-3 shadow-sm"
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{s.label}</p>
            <p className="mt-1 text-xl font-semibold text-slate-900">{s.value}</p>
            <p className="mt-0.5 truncate text-xs text-slate-500">{s.hint}</p>
          </div>
        ))}
      </div>

      <section className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-5">
        <h2 className="text-sm font-semibold text-slate-900">Yeni elan göndər</h2>
        <p className="mt-1 text-xs text-slate-500">
          Saatda maksimum 10 elan. Şagirdlər «Admin elanı» tercihinə görə alır.
        </p>
        <div className="mt-4 space-y-3">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Başlıq *</label>
            <input
              className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm font-medium"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Məs: Sabah imtahan mərkəzləri açıqdır"
              maxLength={255}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Mətn</label>
            <textarea
              className="min-h-[100px] w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm"
              value={body}
              onChange={(e) => setBody(e.target.value)}
              placeholder="Qısa elan mətni…"
              maxLength={4000}
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              disabled={sendMut.isPending || !title.trim()}
              onClick={() => {
                if (
                  window.confirm(
                    `«${title.trim()}» bütün şagirdlərə göndərilsin?`
                  )
                ) {
                  sendMut.mutate();
                }
              }}
            >
              {sendMut.isPending ? "Göndərilir…" : "Göndər"}
            </Button>
            {sendMut.isError ? (
              <p className="text-sm text-red-600">{errMsg(sendMut.error)}</p>
            ) : null}
            {sendMut.isSuccess ? (
              <p className="text-sm text-emerald-700">Növbəyə alındı.</p>
            ) : null}
          </div>
        </div>
      </section>

      <section className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Göndəriş tarixçəsi</h2>
          <button
            type="button"
            className="text-xs font-semibold text-brand hover:underline"
            onClick={() => listQ.refetch()}
          >
            Yenilə
          </button>
        </div>
        {listQ.isLoading ? (
          <p className="px-4 py-10 text-center text-sm text-slate-500">Yüklənir…</p>
        ) : campaigns.length === 0 ? (
          <p className="px-4 py-10 text-center text-sm text-slate-500">Hələ kampaniya yoxdur.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <thead className="bg-slate-50/90 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-3 py-2.5">ID</th>
                  <th className="px-3 py-2.5">Başlıq</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Hədəf</th>
                  <th className="px-3 py-2.5">Göndərildi</th>
                  <th className="px-3 py-2.5">Xəta</th>
                  <th className="px-3 py-2.5">Tarix</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {campaigns.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50/80">
                    <td className="px-3 py-2.5 tabular-nums text-slate-500">{c.id}</td>
                    <td className="max-w-[260px] px-3 py-2.5">
                      <p className="truncate font-semibold text-slate-900">{c.title}</p>
                      {c.body ? (
                        <p className="mt-0.5 truncate text-xs text-slate-500">{c.body}</p>
                      ) : null}
                    </td>
                    <td className="px-3 py-2.5">
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                        {STATUS_LABEL[c.status] ?? c.status}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 tabular-nums">{c.targeted_count}</td>
                    <td className="px-3 py-2.5 tabular-nums text-emerald-700">{c.sent_count}</td>
                    <td className="px-3 py-2.5 tabular-nums text-red-600">{c.failed_count}</td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-xs text-slate-500">
                      {formatDate(c.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
