import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { brainChat, brainHistory } from "../../api/systemBrain";
import PageHeader from "../../components/ui/PageHeader";

export default function SystemBrainPage() {
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const history = useQuery({ queryKey: ["system-brain"], queryFn: brainHistory });
  const chat = useMutation({
    mutationFn: brainChat,
    onSuccess: () => {
      setText("");
      void queryClient.invalidateQueries({ queryKey: ["system-brain"] });
    },
  });

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <PageHeader title="Ümumi beyin" subtitle="Sistemdəki prosesləri yadda saxlayır və sənə uyğun cavab verir." />
      {history.data?.notes?.length ? (
        <div className="flex flex-wrap gap-2">
          {history.data.notes.map((note) => (
            <span key={note} className="rounded-full bg-[#eef2ff] px-3 py-1 text-[12px] text-[#3730a3]">
              {note}
            </span>
          ))}
        </div>
      ) : null}
      <div className="min-h-[320px] space-y-3 rounded-2xl border border-black/[0.06] bg-white p-4">
        {(history.data?.messages ?? []).map((msg, i) => (
          <p
            key={`${msg.role}-${i}`}
            className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-[14px] leading-snug ${
              msg.role === "user" ? "ml-auto bg-[#1d1d1f] text-white" : "bg-[#f5f5f7] text-[#1d1d1f]"
            }`}
          >
            {msg.content}
          </p>
        ))}
        {history.isLoading ? <p className="text-sm text-slate-500">Yüklənir…</p> : null}
        {history.isError ? <p className="text-sm text-red-600">Yaddaş yüklənmədi. Səhifəni yenilə.</p> : null}
        {!history.isLoading && !history.isError && !history.data?.messages.length ? (
          <p className="text-sm text-slate-500">Sualını yaz. Beyin sənin işinə və son proseslərə baxacaq.</p>
        ) : null}
      </div>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          const message = text.trim();
          if (message) chat.mutate(message);
        }}
      >
        <input
          className="h-11 flex-1 rounded-xl border border-black/[0.08] px-3 text-[14px]"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Məsələn: son imtahanların vəziyyəti nədir?"
          maxLength={2000}
        />
        <button
          type="submit"
          className="h-11 rounded-xl bg-[#1d1d1f] px-4 text-[14px] font-medium text-white disabled:opacity-50"
          disabled={chat.isPending || !text.trim()}
        >
          {chat.isPending ? "Düşünür…" : "Soruş"}
        </button>
      </form>
      {chat.isError ? <p className="text-sm text-red-600">Cavab alınmadı. Bir az sonra yenidən yaz.</p> : null}
    </div>
  );
}
