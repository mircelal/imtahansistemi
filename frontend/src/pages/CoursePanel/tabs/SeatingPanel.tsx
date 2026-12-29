import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../../api/client";
import { getApiErrorMessage } from "../../../api/answerSheets";
import Card from "../../../components/ui/Card";
import Button from "../../../components/ui/Button";

type Room = { id: number; name: string; capacity: number };
type Person = {
  order_id: number;
  scope: string;
  scope_title: string;
  student_name: string;
  work_number: string | null;
  grade_level: number | null;
  language_section: string | null;
  room_id: number | null;
  seat_number: number | null;
};
type Seating = { rooms: Room[]; participants: Person[] };
type Draft = { name: string; capacity: string };

const validCap = (c: string) => Number.isInteger(Number(c)) && Number(c) >= 1 && Number(c) <= 1000;
const nextName = (rooms: { name: string }[]) =>
  String(Math.max(0, ...rooms.map((r) => (/^\d+$/.test(r.name) ? Number(r.name) : 0))) + 1);

const input = "min-h-10 rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[14px] text-[#1d1d1f]";
const group = (p: Person) =>
  [p.grade_level ? `${p.grade_level} sinif` : "", p.language_section === "az" ? "Az" : p.language_section === "rus" ? "Rus" : p.language_section]
    .filter(Boolean)
    .join(" · ");
const esc = (v: unknown) =>
  String(v ?? "").replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[ch]!);

function printRooms(title: string, blocks: { room: Room; people: Person[] }[]) {
  const win = window.open("", "_blank");
  if (!win) return false;
  const body = blocks
    .map(
      ({ room, people }) => `<section><h2>Otaq ${esc(room.name)}</h2><p>${esc(title)} · ${people.length} iştirakçı</p>
<table><tr><th>Yer</th><th>Ad soyad</th><th>İş nömrəsi</th><th>Sinif</th><th>İmza</th></tr>${people
        .map((p) => `<tr><td>${p.seat_number}</td><td>${esc(p.student_name)}</td><td>${esc(p.work_number)}</td><td>${esc(group(p))}</td><td style="width:120px"></td></tr>`)
        .join("")}</table></section>`,
    )
    .join("");
  win.document.write(`<!doctype html><meta charset="utf-8"><title>Otaq siyahısı</title><style>
body{font-family:Arial,sans-serif;margin:24px}table{width:100%;border-collapse:collapse}td,th{border:1px solid #999;padding:8px;text-align:left}
section{break-after:page}section:last-child{break-after:auto}</style>${body}`);
  win.document.close();
  win.focus();
  win.print();
  return true;
}

const seatingPath = (courseId: number) => `/api/course-exam-sales/courses/${courseId}/seating`;
const seatRange = (c: string) => (validCap(c) ? (Number(c) === 1 ? "Yer 1" : `Yer 1–${Number(c)}`) : "");
const seatNumbers = (n: number) => Array.from({ length: n }, (_, i) => i + 1);

function useSeating(courseId: number) {
  return useQuery({
    queryKey: ["course-seating", courseId],
    queryFn: async () => (await api.get<Seating>(seatingPath(courseId))).data,
    retry: false,
  });
}

/** Bilet sifarişi → «Otaq 1 · Yer 5» */
export function useSeatLabels(courseId: number) {
  const { data } = useSeating(courseId);
  const names = new Map((data?.rooms ?? []).map((r) => [r.id, r.name]));
  return new Map(
    (data?.participants ?? [])
      .filter((p) => p.room_id != null)
      .map((p) => [p.order_id, `Otaq ${names.get(p.room_id!)} · Yer ${p.seat_number}`]),
  );
}

export default function SeatingPanel({ courseId }: { courseId: number }) {
  const qc = useQueryClient();
  const base = seatingPath(courseId);
  const key = ["course-seating", courseId];
  const { data, isError } = useSeating(courseId);
  const [draftState, setDrafts] = useState<Draft[] | null>(null);
  const [caps, setCaps] = useState<Record<number, string>>({});
  const [scopePick, setScopePick] = useState("");
  const [edit, setEdit] = useState<{ id: number; room: number; seat: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function send(method: "post" | "put" | "delete", path: string, body?: unknown) {
    setBusy(true);
    setErr(null);
    try {
      const res = await api.request<Seating>({ method, url: base + path, data: body });
      qc.setQueryData(key, res.data);
      return true;
    } catch (e) {
      setErr(getApiErrorMessage(e) || "Alınmadı");
      return false;
    } finally {
      setBusy(false);
    }
  }

  if (isError) return <p className="text-[14px] text-[#ff3b30]">Otaqlar yüklənmədi</p>;
  if (!data) return null;

  const drafts = draftState ?? (data.rooms.length ? [] : [{ name: "1", capacity: "" }]);
  const changed = data.rooms.filter((r) => caps[r.id] != null && caps[r.id] !== String(r.capacity));
  const dirty = changed.length > 0 || drafts.length > 0;
  const total = [...data.rooms.map((r) => caps[r.id] ?? String(r.capacity)), ...drafts.map((d) => d.capacity)]
    .reduce((sum, c) => sum + (validCap(c) ? Number(c) : 0), 0);
  const addDraft = () => setDrafts([...drafts, { name: nextName([...data.rooms, ...drafts]), capacity: "" }]);
  const dropDraft = (i: number) => {
    const start = Number(nextName(data.rooms));
    setDrafts(drafts.filter((_, j) => j !== i).map((d, j) => ({ ...d, name: String(start + j) })));
  };

  async function saveRooms() {
    const bad = [...changed.map((r) => ({ name: r.name, capacity: caps[r.id] })), ...drafts].find((r) => !validCap(r.capacity));
    if (bad) return setErr(`Otaq ${bad.name}: 1–1000 arası tutum yazın`);
    setDrafts(drafts);
    for (const r of changed) {
      if (!(await send("put", `/rooms/${r.id}`, { name: r.name, capacity: Number(caps[r.id]) }))) return;
    }
    setCaps({});
    for (let i = 0; i < drafts.length; i++) {
      if (!(await send("post", "/rooms", { name: drafts[i].name, capacity: Number(drafts[i].capacity) }))) return;
      setDrafts(drafts.slice(i + 1));
    }
  }

  const capInput = (name: string, value: string, onChange: (v: string) => void, focus = false) => (
    <input
      aria-label={`Otaq ${name} tutumu`}
      className={`${input} w-20 shrink-0 text-center`}
      inputMode="numeric"
      maxLength={4}
      placeholder="—"
      autoFocus={focus}
      disabled={busy}
      value={value}
      onChange={(e) => {
        setErr(null);
        onChange(e.target.value.replace(/\D/g, ""));
      }}
    />
  );
  const scopes = [...new Map([...data.participants].reverse().map((p) => [p.scope, p.scope_title])).entries()];
  const scope = scopes.find(([s]) => s === scopePick) ?? scopes[0];
  const people = data.participants.filter((p) => p.scope === scope?.[0]);
  const unseated = people.filter((p) => p.room_id == null);
  const blocks = data.rooms.map((room) => ({
    room,
    people: people.filter((p) => p.room_id === room.id).sort((a, b) => a.seat_number! - b.seat_number!),
  }));
  const filled = blocks.filter((b) => b.people.length);
  const print = (list: typeof blocks) => {
    if (!printRooms(scope[1], list)) setErr("Brauzer çap pəncərəsini blokladı");
  };

  const startEdit = (p: Person) =>
    setEdit({ id: p.order_id, room: p.room_id ?? data.rooms[0].id, seat: p.seat_number ? String(p.seat_number) : "" });
  const move = async (id: number, room_id: number, seat_number: number | null) => {
    if (await send("put", `/seats/${id}`, { room_id, seat_number })) setEdit(null);
  };
  const editing = people.find((p) => p.order_id === edit?.id);
  const editRoom = blocks.find((b) => b.room.id === edit?.room);
  const freeSeats = editRoom
    ? seatNumbers(editRoom.room.capacity).filter((n) => !editRoom.people.some((p) => p.seat_number === n && p.order_id !== edit?.id))
    : [];

  const row = (p: Person) => (
    <div key={p.order_id} className="flex flex-wrap items-center gap-3 border-t border-black/5 py-2 text-[14px]">
      <span className="w-20 font-semibold">{p.seat_number ? `Yer ${p.seat_number}` : "—"}</span>
      <span className="min-w-[140px] flex-1">
        {p.student_name} <span className="text-[12px] text-[#6e6e73]">{[p.work_number, group(p)].filter(Boolean).join(" · ")}</span>
      </span>
      {edit?.id === p.order_id ? (
        <span className="flex flex-wrap gap-2">
          <select aria-label="Otaq" className={input} value={edit.room} onChange={(e) => setEdit({ ...edit, room: Number(e.target.value), seat: "" })}>
            {data.rooms.map((r) => <option key={r.id} value={r.id}>Otaq {r.name}</option>)}
          </select>
          <select aria-label="Yer" className={input} value={edit.seat} onChange={(e) => setEdit({ ...edit, seat: e.target.value })}>
            <option value="">{freeSeats.length ? "İlk boş yer" : "Boş yer yoxdur"}</option>
            {freeSeats.map((n) => <option key={n} value={n}>Yer {n}</option>)}
          </select>
          <Button type="button" size="sm" disabled={busy} onClick={() => void move(p.order_id, edit.room, edit.seat ? Number(edit.seat) : null)}>Saxla</Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setEdit(null)}>İmtina</Button>
        </span>
      ) : data.rooms.length ? (
        <button type="button" className="font-semibold text-[#007aff]" onClick={() => startEdit(p)}>
          Dəyiş
        </button>
      ) : null}
    </div>
  );

  return (
    <section className="space-y-3">
      <div className="rounded-[20px] bg-white px-5 py-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <h3 className="text-[17px] font-semibold text-[#1d1d1f]">Otaqlar və yerlər</h3>
        <p className="mt-1 text-[14px] text-[#6e6e73]">
          Müraciət təsdiqlənəndə şagirdə avtomatik otaq və yer verilir. Otaq yazılmayıbsa, bilet yersiz verilir.
        </p>
        <form className="mt-4 max-w-md" onSubmit={(e) => {
          e.preventDefault();
          if (!busy) void saveRooms();
        }} onKeyDown={(e) => {
          if (e.key !== "Enter" || !(e.target instanceof HTMLInputElement)) return;
          e.preventDefault();
          const fields = [...e.currentTarget.querySelectorAll("input")];
          const next = fields[fields.indexOf(e.target) + 1];
          if (next) next.focus();
          else if (validCap(e.target.value)) addDraft();
        }}>
          {data.rooms.length + drafts.length ? (
            <div className="mb-1 flex gap-2 px-0.5 text-[13px] text-[#6e6e73]"><span className="w-16 shrink-0">Otaq</span><span className="w-20 shrink-0 text-center">Yer sayı</span><span className="min-w-0 flex-1">Yerlər</span></div>
          ) : null}
          <div className="max-h-[420px] space-y-2 overflow-y-auto p-0.5 text-[14px]">
            {data.rooms.map((r) => (
              <div key={r.id} className="flex items-center gap-2">
                <strong className="w-16 shrink-0 truncate">Otaq {r.name}</strong>
                {capInput(r.name, caps[r.id] ?? String(r.capacity), (v) => setCaps({ ...caps, [r.id]: v }))}
                <span className="min-w-0 flex-1 text-[#6e6e73]">{seatRange(caps[r.id] ?? String(r.capacity))}</span>
                <button type="button" disabled={busy} aria-label={`Otaq ${r.name} sil`} className="shrink-0 px-1 font-semibold text-[#ff3b30]" onClick={() => {
                  if (window.confirm(`Otaq ${r.name} silinsin? Buradakı şagirdlərin yeri boşalacaq.`)) void send("delete", `/rooms/${r.id}`);
                }}>Sil</button>
              </div>
            ))}
            {drafts.map((d, i) => (
              <div key={d.name} className="flex items-center gap-2">
                <strong className="w-16 shrink-0">Otaq {d.name}</strong>
                {capInput(d.name, d.capacity, (v) => setDrafts(drafts.map((x, j) => (j === i ? { ...x, capacity: v } : x))), draftState != null && i === drafts.length - 1)}
                <span className="min-w-0 flex-1 text-[#6e6e73]">{seatRange(d.capacity)}</span>
                <button type="button" disabled={busy} aria-label={`Otaq ${d.name} sil`} className="shrink-0 px-1 font-semibold text-[#ff3b30]" onClick={() => dropDraft(i)}>Sil</button>
              </div>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Button type="button" size="sm" variant="secondary" disabled={busy} onClick={addDraft}>+ Otaq əlavə et</Button>
            {dirty ? <Button type="submit" size="sm" disabled={busy}>Saxla</Button> : null}
            {total ? <span className="text-[13px] text-[#6e6e73]">Cəmi: {total} yer</span> : null}
          </div>
        </form>
        {err ? <p role="alert" className="mt-3 rounded-[12px] bg-[#ff3b30]/10 px-3 py-2 text-[14px]">{err}</p> : null}
      </div>

      {data.rooms.length && scope ? (
        <div className="flex flex-wrap items-center gap-2">
          <select aria-label="Sessiya" className={input} value={scope[0]} onChange={(e) => setScopePick(e.target.value)}>
            {scopes.map(([s, t]) => <option key={s} value={s}>{t}</option>)}
          </select>
          {unseated.length ? <Button type="button" size="sm" disabled={busy} onClick={() => void send("post", "/auto")}>Avtomatik yerləşdir</Button> : null}
          {filled.length ? <Button type="button" size="sm" variant="secondary" onClick={() => print(filled)}>Hamısını çap et</Button> : null}
        </div>
      ) : null}

      {data.rooms.length ? (
        <p className="text-[13px] text-[#6e6e73]">
          {editing
            ? `${editing.student_name}: köçürmək üçün boş yerə basın.`
            : scope
              ? "Mavi yerlər tutulub. Şagirdin yerini dəyişmək üçün tutulan yerə basın."
              : "Təsdiqlənmiş iştirakçı olanda yerlər avtomatik bölünəcək."}
        </p>
      ) : null}

      {blocks.map((b) => {
        const bySeat = new Map(b.people.map((p) => [p.seat_number, p]));
        return (
          <Card key={b.room.id} padding="none" className="p-4">
            <div className="flex flex-wrap items-center gap-3 pb-2 text-[14px]">
              <strong className="flex-1 text-[15px]">Otaq {b.room.name} <span className="font-normal text-[#6e6e73]">· {b.people.length}/{b.room.capacity} yer</span></strong>
              {b.people.length ? <button type="button" className="font-semibold text-[#007aff]" onClick={() => print([b])}>Çap et</button> : null}
            </div>
            <div className="mb-3 grid max-h-64 grid-cols-[repeat(auto-fill,minmax(44px,1fr))] gap-1.5 overflow-y-auto">
              {seatNumbers(b.room.capacity).map((n) => {
                const who = bySeat.get(n);
                const label = `Otaq ${b.room.name}, yer ${n}: ${who ? who.student_name : "boş"}`;
                const tone = who ? (who.order_id === editing?.order_id ? "bg-[#1d1d1f] text-white" : "bg-[#007aff] text-white") : "bg-[#f2f2f7] text-[#6e6e73]";
                return (
                  <button key={n} type="button" title={label} aria-label={label} disabled={busy || (!who && !editing)}
                    className={`h-10 rounded-[8px] text-[13px] font-semibold ${tone} ${!who && editing ? "ring-1 ring-inset ring-[#007aff]" : ""}`}
                    onClick={() => (who ? startEdit(who) : editing && void move(editing.order_id, b.room.id, n))}>
                    {n}
                  </button>
                );
              })}
            </div>
            {b.people.map(row)}
          </Card>
        );
      })}

      {data.rooms.length && unseated.length ? (
        <Card padding="none" className="p-4">
          <strong className="block pb-2 text-[15px]">Yeri olmayanlar ({unseated.length})</strong>
          {unseated.map(row)}
        </Card>
      ) : null}
    </section>
  );
}
