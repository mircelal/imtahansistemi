import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  createBonusReward,
  createBonusRule,
  deleteBonusReward,
  deleteBonusRule,
  listAdminAwards,
  listBonusRewards,
  listBonusRules,
  manualAwardBonus,
  REWARD_TYPE_LABELS,
  updateBonusReward
} from "../../api/bonuses";
import Button from "../../components/ui/Button";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";

const TRIGGER_LABELS: Record<string, string> = {
  exam_score: "İmtahan faizi",
  subject_score: "Fənn faizi",
  attempt_count: "Cəhd sayı",
  performance_band: "Ümumi səviyyə"
};

export default function AdminBonusesPage() {
  const qc = useQueryClient();
  const rewardsQ = useQuery({ queryKey: ["bonus-rewards"], queryFn: () => listBonusRewards() });
  const rulesQ = useQuery({ queryKey: ["bonus-rules"], queryFn: () => listBonusRules() });
  const awardsQ = useQuery({ queryKey: ["bonus-awards"], queryFn: () => listAdminAwards() });

  const [title, setTitle] = useState("");
  const [desc, setDesc] = useState("");
  const [rtype, setRtype] = useState("certificate");
  const [payloadJson, setPayloadJson] = useState('{"download_url":""}');

  const [ruleName, setRuleName] = useState("");
  const [ruleRewardId, setRuleRewardId] = useState<number | "">("");
  const [trigger, setTrigger] = useState("exam_score");
  const [minPercent, setMinPercent] = useState("80");
  const [subjectCode, setSubjectCode] = useState("");
  const [minAttempts, setMinAttempts] = useState("5");
  const [band, setBand] = useState("excellent");

  const [awardStudentId, setAwardStudentId] = useState("");
  const [awardRewardId, setAwardRewardId] = useState<number | "">("");
  const [awardNote, setAwardNote] = useState("");

  const createRewardMut = useMutation({
    mutationFn: async () => {
      let payload: Record<string, unknown> = {};
      try {
        payload = JSON.parse(payloadJson || "{}");
      } catch {
        throw new Error("Payload JSON düzgün deyil");
      }
      return createBonusReward({
        title: title.trim(),
        description: desc.trim() || null,
        reward_type: rtype,
        payload
      });
    },
    onSuccess: async () => {
      setTitle("");
      setDesc("");
      await qc.invalidateQueries({ queryKey: ["bonus-rewards"] });
    }
  });

  const createRuleMut = useMutation({
    mutationFn: async () => {
      if (ruleRewardId === "") throw new Error("Mükafat seçin");
      const conditions: Record<string, unknown> = {};
      if (trigger === "exam_score" || trigger === "subject_score") {
        conditions.min_percent = Number(minPercent);
      }
      if (trigger === "subject_score") conditions.subject_code = subjectCode.trim();
      if (trigger === "attempt_count") conditions.min_attempts = Number(minAttempts);
      if (trigger === "performance_band") conditions.band = band;
      return createBonusRule({
        reward_id: Number(ruleRewardId),
        name: ruleName.trim(),
        trigger_type: trigger,
        conditions
      });
    },
    onSuccess: async () => {
      setRuleName("");
      await qc.invalidateQueries({ queryKey: ["bonus-rules"] });
    }
  });

  const manualMut = useMutation({
    mutationFn: () =>
      manualAwardBonus({
        student_id: Number(awardStudentId),
        reward_id: Number(awardRewardId),
        note: awardNote.trim() || null
      }),
    onSuccess: async () => {
      setAwardNote("");
      await qc.invalidateQueries({ queryKey: ["bonus-awards"] });
    }
  });

  return (
    <div className="page-container space-y-6 pb-12">
      <PageHeader title="Bonus və mükafatlar" subtitle="Kataloq, avtomatik qaydalar və əl ilə vermə" />

      <section className={`${hig.card} space-y-3 p-5`}>
        <h2 className="text-[18px] font-semibold">Yeni mükafat</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <input
            className={inputCls}
            placeholder="Başlıq"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
          <select className={inputCls} value={rtype} onChange={(e) => setRtype(e.target.value)}>
            {Object.entries(REWARD_TYPE_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>
        <textarea className={inputCls} rows={2} placeholder="Təsvir" value={desc} onChange={(e) => setDesc(e.target.value)} />
        <textarea
          className={inputCls}
          rows={2}
          placeholder='Payload JSON (məs. {"download_url":"https://..."})'
          value={payloadJson}
          onChange={(e) => setPayloadJson(e.target.value)}
        />
        <Button
          type="button"
          disabled={!title.trim() || createRewardMut.isPending}
          onClick={() => createRewardMut.mutate()}
        >
          Əlavə et
        </Button>
        {createRewardMut.isError ? (
          <p className="text-sm text-rose-600">
            {createRewardMut.error instanceof Error ? createRewardMut.error.message : "Xəta"}
          </p>
        ) : null}
      </section>

      <section className={`${hig.card} p-5`}>
        <h2 className="mb-3 text-[18px] font-semibold">Kataloq</h2>
        <ul className="space-y-2">
          {(rewardsQ.data || []).map((r) => (
            <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#f2f2f7] px-3 py-2">
              <div>
                <p className="font-medium text-[#1d1d1f]">
                  #{r.id} {r.title}
                </p>
                <p className="text-[13px] text-[#6e6e73]">
                  {REWARD_TYPE_LABELS[r.reward_type] || r.reward_type} · verilən: {r.awarded_count}
                  {r.stock_limit != null ? ` / ${r.stock_limit}` : ""} · {r.is_active ? "aktiv" : "deaktiv"}
                </p>
              </div>
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    updateBonusReward(r.id, { is_active: !r.is_active }).then(() =>
                      qc.invalidateQueries({ queryKey: ["bonus-rewards"] })
                    )
                  }
                >
                  {r.is_active ? "Deaktiv" : "Aktiv"}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="danger"
                  onClick={() =>
                    deleteBonusReward(r.id).then(() => qc.invalidateQueries({ queryKey: ["bonus-rewards"] }))
                  }
                >
                  Sil
                </Button>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className={`${hig.card} space-y-3 p-5`}>
        <h2 className="text-[18px] font-semibold">Avtomatik qayda</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <input className={inputCls} placeholder="Qayda adı" value={ruleName} onChange={(e) => setRuleName(e.target.value)} />
          <select
            className={inputCls}
            value={ruleRewardId === "" ? "" : String(ruleRewardId)}
            onChange={(e) => setRuleRewardId(e.target.value ? Number(e.target.value) : "")}
          >
            <option value="">Mükafat seçin</option>
            {(rewardsQ.data || []).map((r) => (
              <option key={r.id} value={r.id}>
                #{r.id} {r.title}
              </option>
            ))}
          </select>
          <select className={inputCls} value={trigger} onChange={(e) => setTrigger(e.target.value)}>
            {Object.entries(TRIGGER_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          {trigger === "exam_score" || trigger === "subject_score" ? (
            <input
              className={inputCls}
              type="number"
              placeholder="Min faiz"
              value={minPercent}
              onChange={(e) => setMinPercent(e.target.value)}
            />
          ) : null}
          {trigger === "subject_score" ? (
            <input
              className={inputCls}
              placeholder="Fənn kodu"
              value={subjectCode}
              onChange={(e) => setSubjectCode(e.target.value)}
            />
          ) : null}
          {trigger === "attempt_count" ? (
            <input
              className={inputCls}
              type="number"
              placeholder="Min cəhd"
              value={minAttempts}
              onChange={(e) => setMinAttempts(e.target.value)}
            />
          ) : null}
          {trigger === "performance_band" ? (
            <select className={inputCls} value={band} onChange={(e) => setBand(e.target.value)}>
              <option value="excellent">Əla</option>
              <option value="good">Yaxşı</option>
              <option value="developing">İnkişafda</option>
              <option value="needs_support">Dəstək lazımdır</option>
            </select>
          ) : null}
        </div>
        <Button type="button" disabled={!ruleName.trim() || createRuleMut.isPending} onClick={() => createRuleMut.mutate()}>
          Qayda yarat
        </Button>
        <ul className="mt-3 space-y-2">
          {(rulesQ.data || []).map((r) => (
            <li key={r.id} className="flex items-center justify-between rounded-xl bg-[#f2f2f7] px-3 py-2 text-sm">
              <span>
                {r.name} → {r.reward_title} ({TRIGGER_LABELS[r.trigger_type] || r.trigger_type})
              </span>
              <Button
                type="button"
                size="sm"
                variant="danger"
                onClick={() => deleteBonusRule(r.id).then(() => qc.invalidateQueries({ queryKey: ["bonus-rules"] }))}
              >
                Sil
              </Button>
            </li>
          ))}
        </ul>
      </section>

      <section className={`${hig.card} space-y-3 p-5`}>
        <h2 className="text-[18px] font-semibold">Əl ilə vermə</h2>
        <div className="grid gap-3 sm:grid-cols-3">
          <input
            className={inputCls}
            placeholder="Şagird ID"
            value={awardStudentId}
            onChange={(e) => setAwardStudentId(e.target.value)}
          />
          <select
            className={inputCls}
            value={awardRewardId === "" ? "" : String(awardRewardId)}
            onChange={(e) => setAwardRewardId(e.target.value ? Number(e.target.value) : "")}
          >
            <option value="">Mükafat</option>
            {(rewardsQ.data || []).map((r) => (
              <option key={r.id} value={r.id}>
                #{r.id} {r.title}
              </option>
            ))}
          </select>
          <input className={inputCls} placeholder="Qeyd" value={awardNote} onChange={(e) => setAwardNote(e.target.value)} />
        </div>
        <Button
          type="button"
          disabled={!awardStudentId || awardRewardId === "" || manualMut.isPending}
          onClick={() => manualMut.mutate()}
        >
          Ver
        </Button>
        {manualMut.isError ? (
          <p className="text-sm text-rose-600">
            {manualMut.error instanceof Error ? manualMut.error.message : "Xəta"}
          </p>
        ) : null}

        <h3 className="pt-2 text-[15px] font-semibold">Son verilənlər</h3>
        <ul className="space-y-1 text-sm">
          {(awardsQ.data || []).slice(0, 20).map((a) => (
            <li key={a.id} className="rounded-lg bg-[#f2f2f7] px-3 py-2">
              #{a.id} şagird {a.student_id} → {a.reward_title} ({a.source}/{a.status})
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

const inputCls =
  "w-full min-h-11 rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none focus:ring-4 focus:ring-[#007aff]/20";
