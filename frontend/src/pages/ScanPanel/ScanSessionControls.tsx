import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { listOperators } from "../../api/auth";
import { listExams } from "../../api/exams";
import { listExamSessions } from "../../api/examSessions";
import { createScanSession, ensureScanSession, listScanSessions } from "../../api/scans";
import { useAuthStore } from "../../store/authStore";
import { formatDateTimeShort } from "../../utils/dateFormat";

type Props = {
  examFilter: number | null;
  sessionId: number | null;
  onSessionChange: (id: number | null, meta?: { status?: string }) => void;
};

function sessionStatusAz(status: string): string {
  switch (status) {
    case "pending":
      return "yükləmə gözləyir";
    case "processing":
      return "emal olunur";
    case "done":
      return "bitib";
    case "error":
      return "xəta";
    default:
      return status;
  }
}

const fieldClass =
  "mt-1 min-h-11 rounded-[12px] border-0 bg-[#f2f2f7] px-3 py-2 font-normal text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30";

export default function ScanSessionControls({ examFilter, sessionId, onSessionChange }: Props) {
  const user = useAuthStore((s) => s.user);
  const canManageSessions = user?.role === "admin" || user?.role === "manager";
  const canNewBatch = user != null && user.role !== "student";
  const autoPickedRef = useRef(false);
  const queryClient = useQueryClient();

  const sessionsQuery = useQuery({
    queryKey: ["scan-sessions", examFilter],
    queryFn: () => listScanSessions(examFilter ?? undefined),
  });
  const examsQuery = useQuery({ queryKey: ["exams"], queryFn: () => listExams() });
  const cavabSessionsQuery = useQuery({
    queryKey: ["exam-sessions"],
    queryFn: () => listExamSessions(),
    enabled: canManageSessions && examFilter == null,
  });
  const [cavabSessionId, setCavabSessionId] = useState<number | "">("");
  const examsForBatch = useMemo(() => {
    const rows = examsQuery.data ?? [];
    if (cavabSessionId === "") return rows;
    return rows.filter((ex) => ex.session_id === cavabSessionId);
  }, [examsQuery.data, cavabSessionId]);
  const operatorsQuery = useQuery({
    queryKey: ["operators"],
    queryFn: listOperators,
    enabled: canManageSessions,
  });

  const sessions = sessionsQuery.data ?? [];
  const filteredSessions = examFilter != null ? sessions.filter((s) => s.exam_id === examFilter) : sessions;
  const selected = filteredSessions.find((s) => s.id === sessionId) ?? null;

  useEffect(() => {
    if (examFilter != null) return;
    if (autoPickedRef.current || sessionId != null || !filteredSessions.length) return;
    autoPickedRef.current = true;
    onSessionChange(filteredSessions[0]!.id, { status: filteredSessions[0]!.status });
  }, [examFilter, filteredSessions, sessionId, onSessionChange]);

  const newBatchMut = useMutation({
    mutationFn: () => ensureScanSession(examFilter!, true),
    onSuccess: async (row) => {
      await queryClient.invalidateQueries({ queryKey: ["scan-sessions", examFilter] });
      onSessionChange(row.id, { status: row.status });
      autoPickedRef.current = true;
    },
  });

  const createFormDefaults = () => {
    const ops = operatorsQuery.data ?? [];
    const preferred =
      ops.find((o) => o.id === user?.id)?.id ??
      ops.find((o) => o.role === "operator")?.id ??
      ops[0]?.id ??
      0;
    return {
      exam_id: examFilter ?? examsForBatch[0]?.id ?? 0,
      operator_id: user?.role === "operator" ? user.id : preferred,
    };
  };

  const roleAz = (r: string) =>
    r === "admin" ? "administrator" : r === "manager" ? "menecer" : r === "operator" ? "operator" : r;

  const handleCreate = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!canManageSessions) return;
    const fd = new FormData(e.currentTarget);
    const exam_id = Number(fd.get("exam_id"));
    const operator_id = Number(fd.get("operator_id"));
    if (!exam_id || !operator_id) return;
    const row = await createScanSession({ exam_id, operator_id });
    sessionsQuery.refetch();
    onSessionChange(row.id, { status: row.status });
    autoPickedRef.current = true;
  };

  const defaults = createFormDefaults();
  const standalone = examFilter == null;

  return (
    <section className={standalone ? "rounded-[20px] bg-white p-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]" : ""}>
      {standalone ? (
        <h3 className="text-[17px] font-semibold text-[#1d1d1f]">Skan partiyası</h3>
      ) : null}

      <div className={`flex flex-col gap-3 sm:flex-row sm:items-end ${standalone ? "mt-3" : ""}`}>
        <label className="flex min-w-[260px] flex-1 flex-col text-[13px] font-medium text-[#6e6e73]">
          Partiya
          <select
            className={fieldClass}
            value={sessionId ?? ""}
            onChange={(e) => {
              const v = e.target.value;
              if (v === "") {
                onSessionChange(null);
                return;
              }
              const id = Number(v);
              const row = filteredSessions.find((s) => s.id === id);
              onSessionChange(id, { status: row?.status });
            }}
          >
            <option value="">— partiya seçin —</option>
            {filteredSessions.map((s) => (
              <option key={s.id} value={s.id}>
                №{s.id} · {s.processed_images}/{s.total_images} skan · {sessionStatusAz(s.status)}
                {s.created_at ? ` · ${formatDateTimeShort(s.created_at)}` : ""}
                {examFilter == null ? ` · ${s.operator_full_name ?? s.operator_id}` : ""}
                {examFilter == null && s.exam_title ? ` · ${s.exam_title}` : ""}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde]"
          onClick={() => sessionsQuery.refetch()}
          disabled={sessionsQuery.isFetching}
        >
          Yenilə
        </button>
        {examFilter != null && canNewBatch && (
          <button
            type="button"
            className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6] disabled:opacity-40"
            disabled={newBatchMut.isPending}
            onClick={() => newBatchMut.mutate()}
          >
            {newBatchMut.isPending ? "Açılır…" : "Yeni partiya"}
          </button>
        )}
      </div>

      {selected && (selected.status === "done" || selected.status === "error") && (
        <p className="mt-3 text-[13px] text-[#6e6e73]">
          Bu partiya {selected.status === "done" ? "bitib" : "xəta ilə bitib"} — yoxlanılmış cavablar saxlanır. Əlavə
          kart üçün <strong className="font-semibold text-[#1d1d1f]">Yeni partiya</strong> basın.
        </p>
      )}

      {examFilter != null && filteredSessions.length === 0 && !sessionsQuery.isLoading && (
        <p className="mt-2 text-[13px] text-[#6e6e73]">Bu imtahan üçün hələ skan partiyası yoxdur — avtomatik yaradılır.</p>
      )}

      {sessionsQuery.isError && <p className="mt-2 text-[13px] text-[#ff3b30]">Partiya siyahısı yüklənmədi.</p>}
      {newBatchMut.isError && <p className="mt-2 text-[13px] text-[#ff3b30]">Yeni partiya açıla bilmədi.</p>}

      {canManageSessions && examFilter == null && (
        <form
          key={`new-scan-${cavabSessionId}-${defaults.exam_id}-${defaults.operator_id}-all`}
          className="mt-5 border-t border-[#f2f2f7] pt-4"
          onSubmit={handleCreate}
        >
          <h4 className="text-[15px] font-semibold text-[#1d1d1f]">Yeni partiya</h4>
          <p className="mt-1 text-[13px] text-[#6e6e73]">Köhnə nəticələr saxlanılır. Yeni yükləmə üçün ayrı partiya yaradın.</p>
          <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-end">
            <label className="flex flex-col text-[13px] font-medium text-[#6e6e73]">
              Sessiya
              <select
                className={`${fieldClass} min-w-[200px]`}
                value={cavabSessionId}
                onChange={(e) => setCavabSessionId(e.target.value ? Number(e.target.value) : "")}
              >
                <option value="">Hamısı</option>
                {(cavabSessionsQuery.data ?? []).map((session) => (
                  <option key={session.id} value={session.id}>
                    {session.title}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col text-[13px] font-medium text-[#6e6e73]">
              İmtahan
              <select name="exam_id" className={`${fieldClass} min-w-[200px]`} defaultValue={defaults.exam_id || ""} required>
                {examsForBatch.map((ex) => (
                  <option key={ex.id} value={ex.id}>
                    {ex.title} (#{ex.id})
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col text-[13px] font-medium text-[#6e6e73]">
              Operator (icraçı)
              <select
                name="operator_id"
                className={`${fieldClass} min-w-[220px]`}
                defaultValue={defaults.operator_id || ""}
                required
                disabled={operatorsQuery.isLoading || operatorsQuery.isError}
              >
                {(operatorsQuery.data ?? []).map((op) => (
                  <option key={op.id} value={op.id}>
                    {op.full_name} · {roleAz(op.role)} · {op.email}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="submit"
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6] disabled:opacity-40"
              disabled={operatorsQuery.isLoading || !operatorsQuery.data?.length}
            >
              Partiya yarat
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
