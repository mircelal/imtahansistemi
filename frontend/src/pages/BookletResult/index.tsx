import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../../api/client";

type BookletResult = {
  student_name: string;
  exam_title: string;
  ready: boolean;
  message: string | null;
  score: number | null;
  max_score: number | null;
  percent: number | null;
};

export default function BookletResultPage() {
  const { token = "" } = useParams();
  const [data, setData] = useState<BookletResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    api
      .get<BookletResult>(`/api/public/results/booklet/${encodeURIComponent(token)}`)
      .then((res) => {
        if (!cancelled) setData(res.data);
      })
      .catch(() => {
        if (!cancelled) setError("Kitabça tapılmadı.");
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f5f5f7] p-5">
      <div className="w-full max-w-sm rounded-[20px] bg-white p-6 text-center shadow-sm">
        {error ? <p className="text-[15px] text-[#d70015]">{error}</p> : null}
        {!error && !data ? <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p> : null}
        {data ? (
          <>
            <p className="text-[13px] text-[#6e6e73]">{data.exam_title}</p>
            <h1 className="mt-1 text-[20px] font-semibold text-[#1d1d1f]">{data.student_name}</h1>
            {data.ready ? (
              <>
                <p className="mt-5 text-[44px] font-bold tabular-nums text-[#007aff]">
                  {data.score ?? "—"}
                  <span className="text-[20px] font-semibold text-[#6e6e73]"> / {data.max_score ?? "—"}</span>
                </p>
                {data.percent != null ? (
                  <p className="text-[17px] font-semibold text-[#1d1d1f]">{Math.round(data.percent * 10) / 10}%</p>
                ) : null}
              </>
            ) : (
              <p className="mt-5 rounded-[12px] bg-[#ff9500]/12 px-3 py-3 text-[15px] text-[#1d1d1f]">{data.message}</p>
            )}
          </>
        ) : null}
      </div>
    </div>
  );
}
