import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { claimMyBonus, fetchMyBonuses, REWARD_TYPE_LABELS } from "../../api/bonuses";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";

export default function StudentBonusesPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["my-bonuses"], queryFn: fetchMyBonuses });
  const claimMut = useMutation({
    mutationFn: (id: number) => claimMyBonus(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-bonuses"] })
  });

  return (
    <div className="page-container space-y-4 pb-10">
      <PageHeader title="Bonus və mükafatlar" subtitle="Nailiyyətlərinizə görə qazandığınız hədiyyələr" />

      {q.isLoading ? <div className="h-32 animate-pulse rounded-2xl bg-[#e8e8ed]" /> : null}
      {q.isError ? <p className="text-sm text-rose-600">Mükafatlar yüklənmədi.</p> : null}

      {!q.isLoading && (q.data?.length ?? 0) === 0 ? (
        <div className={`${hig.card} p-6 text-[15px] text-[#6e6e73]`}>
          Hələ mükafat yoxdur. İmtahan nəticələrinə və nailiyyətlərə görə bonuslar burada görünəcək.
        </div>
      ) : null}

      <ul className="space-y-3">
        {(q.data || []).map((a) => (
          <li key={a.id} className={`${hig.card} p-4`}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-[17px] font-semibold text-[#1d1d1f]">{a.reward_title || "Mükafat"}</p>
                <p className="text-[13px] text-[#6e6e73]">
                  {REWARD_TYPE_LABELS[a.reward_type || ""] || a.reward_type} ·{" "}
                  {a.source === "automatic" ? "Avtomatik" : "Admin"} · {a.status}
                </p>
                {a.reward_description ? (
                  <p className="mt-2 text-[14px] text-[#1d1d1f]">{a.reward_description}</p>
                ) : null}
                {a.note ? <p className="mt-1 text-[13px] text-[#6e6e73]">{a.note}</p> : null}
                {typeof a.reward_payload?.download_url === "string" ? (
                  <a
                    href={String(a.reward_payload.download_url)}
                    className="mt-2 inline-block text-[14px] font-medium text-[#007aff]"
                    target="_blank"
                    rel="noreferrer"
                  >
                    Materialı aç
                  </a>
                ) : null}
              </div>
              {a.status === "awarded" ? (
                <button
                  type="button"
                  className="rounded-full bg-[#007aff] px-4 py-2 text-[14px] font-medium text-white disabled:opacity-50"
                  disabled={claimMut.isPending}
                  onClick={() => claimMut.mutate(a.id)}
                >
                  Tələb et
                </button>
              ) : (
                <span className="rounded-full bg-[#e8e8ed] px-3 py-1 text-[12px] font-medium text-[#1d1d1f]">
                  {a.status === "claimed" ? "Tələb olunub" : a.status === "delivered" ? "Çatdırılıb" : a.status}
                </span>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
