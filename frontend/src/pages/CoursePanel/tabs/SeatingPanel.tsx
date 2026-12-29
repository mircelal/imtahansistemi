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

export default function SeatingPanel({ courseId }: { courseId: number }) {
  const qc = useQueryClient();
  const base = `/api/course-exam-sales/courses/${courseId}/seating`;
  const key = ["course-seating", courseId];
  const { data, isError } = useQuery({ queryKey: key, queryFn: async () => (await api.get<Seating>(base)).data, retry: false });
  const [name, setName] = useState("");
  const [capacity, setCapacity] = useState("20");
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

  const valid = (n: string, c: string) => {
    const ok = n.trim() && Number.isInteger(Number(c)) && Number(c) >= 1 && Number(c) <= 1000;
    if (!ok) setErr("Otağın adını və 1–1000 arası tutumu yazın");
    return Boolean(ok);
  };

  if (isError) return <p className="text-[14px] text-[#ff3b30]">Otaqlar yüklənmədi</p>;
  if (!data) return null;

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

  const row = (p: Person) => (
    <div key={p.order_id} className="flex flex-wrap items-center gap-3 border-t border-black/5 py-2 text-[14px]">
      <span className="w-14 font-semibold">{p.seat_number ? `№ ${p.seat_number}` : "—"}</span>
      <span className="min-w-[140px] flex-1">
        {p.student_name} <span className="text-[12px] text-[#6e6e73]">{[p.work_number, group(p)].filter(Boolean).join(" · ")}</span>
      </span>
      {edit?.id === p.order_id ? (
        <span className="flex flex-wrap gap-2">
          <select aria-label="Otaq" className={input} value={edit.room} onChange={(e) => setEdit({ ...edit, room: Number(e.target.value), seat: "" })}>
            {data.rooms.map((r) => <option key={r.id} value={r.id}>Otaq {r.name}</option>)}
          </select>
          <input aria-label="Yer" className={`${input} w-24`} inputMode="numeric" placeholder="Yer" value={edit.seat} onChange={(e) => setEdit({ ...edit, seat: e.target.value })} />
          <Button type="button" size="sm" disabled={busy} onClick={async () => {
            if (await send("put", `/seats/${p.order_id}`, { room_id: edit.room, seat_number: edit.seat ? Number(edit.seat) || 0 : null })) setEdit(null);
          }}>Saxla</Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setEdit(null)}>İmtina</Button>
        </span>
      ) : data.rooms.length ? (
        <button type="button" className="font-semibold text-[#007aff]" onClick={() => setEdit({ id: p.order_id, room: p.room_id ?? data.rooms[0].id, seat: p.seat_number ? String(p.seat_number) : "" })}>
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
        <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={async (e) => {
          e.preventDefault();
          if (valid(name, capacity) && (await send("post", "/rooms", { name, capacity: Number(capacity) }))) setName("");
        }}>
          <label className="text-[13px] text-[#6e6e73]">Otaq nömrəsi
            <input className={`${input} mt-1 block w-36`} maxLength={32} placeholder="3" value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="text-[13px] text-[#6e6e73]">Yer sayı
            <input className={`${input} mt-1 block w-24`} inputMode="numeric" value={capacity} onChange={(e) => setCapacity(e.target.value)} />
          </label>
          <Button type="submit" size="sm" disabled={busy}>Otaq əlavə et</Button>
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

      {blocks.map((b) => (
        <Card key={b.room.id} padding="none" className="p-4">
          <div className="flex flex-wrap items-center gap-3 pb-2 text-[14px]">
            <strong className="flex-1 text-[15px]">Otaq {b.room.name} <span className="font-normal text-[#6e6e73]">· {b.people.length}/{b.room.capacity} yer</span></strong>
            {b.people.length ? <button type="button" className="font-semibold text-[#007aff]" onClick={() => print([b])}>Çap et</button> : null}
            <button type="button" className="font-semibold text-[#007aff]" onClick={() => {
              const c = window.prompt(`Otaq ${b.room.name}: yer sayı`, String(b.room.capacity));
              if (c != null && valid(b.room.name, c)) void send("put", `/rooms/${b.room.id}`, { name: b.room.name, capacity: Number(c) });
            }}>Tutum</button>
            <button type="button" className="font-semibold text-[#ff3b30]" onClick={() => {
              if (window.confirm(`Otaq ${b.room.name} silinsin? Buradakı şagirdlərin yeri boşalacaq.`)) void send("delete", `/rooms/${b.room.id}`);
            }}>Sil</button>
          </div>
          {b.people.map(row)}
        </Card>
      ))}

      {data.rooms.length && unseated.length ? (
        <Card padding="none" className="p-4">
          <strong className="block pb-2 text-[15px]">Yeri olmayanlar ({unseated.length})</strong>
          {unseated.map(row)}
        </Card>
      ) : null}
    </section>
  );
}
