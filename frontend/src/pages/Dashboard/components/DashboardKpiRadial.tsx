import {
  Legend,
  PolarAngleAxis,
  RadialBar,
  RadialBarChart,
  ResponsiveContainer,
  Tooltip,
} from "recharts";

export type KpiRadialItem = {
  name: string;
  value: number;
  fill: string;
  detail?: string;
};

type Props = {
  items: KpiRadialItem[];
  /** Center label under the average % */
  centerCaption?: string;
};

/**
 * Recharts RadialBarChart — standart KPI / progress radial qrafik.
 * domain [0, 100] ilə faiz göstəriciləri.
 */
export default function DashboardKpiRadial({ items, centerCaption = "orta" }: Props) {
  const data = items.map((item) => ({
    ...item,
    value: Math.max(0, Math.min(100, Math.round(item.value))),
  }));

  const avg =
    data.length > 0 ? Math.round(data.reduce((s, d) => s + d.value, 0) / data.length) : 0;

  return (
    <div className="relative h-[240px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <RadialBarChart
          cx="42%"
          cy="50%"
          innerRadius="28%"
          outerRadius="92%"
          barSize={14}
          data={data}
          startAngle={90}
          endAngle={-270}
        >
          <PolarAngleAxis type="number" domain={[0, 100]} tick={false} />
          <RadialBar
            background={{ fill: "#f2f2f7" }}
            dataKey="value"
            cornerRadius={8}
          />
          <Tooltip
            cursor={false}
            formatter={(value: number, name: string, props) => {
              const detail = (props?.payload as KpiRadialItem | undefined)?.detail;
              return [`${value}%${detail ? ` · ${detail}` : ""}`, name];
            }}
            contentStyle={{
              borderRadius: 12,
              border: "none",
              boxShadow: "0 4px 16px rgb(0 0 0 / 0.1)",
              fontSize: 13,
              color: "#1d1d1f",
            }}
          />
          <Legend
            iconSize={10}
            iconType="circle"
            layout="vertical"
            verticalAlign="middle"
            align="right"
            formatter={(value, entry) => {
              const pct = (entry?.payload as KpiRadialItem | undefined)?.value ?? 0;
              return (
                <span className="text-[13px] text-[#1d1d1f]">
                  {value}{" "}
                  <span className="tabular-nums font-semibold text-[#6e6e73]">{pct}%</span>
                </span>
              );
            }}
            wrapperStyle={{ paddingLeft: 8, lineHeight: "28px" }}
          />
        </RadialBarChart>
      </ResponsiveContainer>

      <div
        className="pointer-events-none absolute left-[42%] top-1/2 -translate-x-1/2 -translate-y-1/2 text-center"
        aria-hidden
      >
        <p className="text-[26px] font-semibold tabular-nums tracking-tight leading-none text-[#1d1d1f]">
          {avg}%
        </p>
        <p className="mt-1 text-[11px] font-medium uppercase tracking-[0.06em] text-[#86868b]">
          {centerCaption}
        </p>
      </div>
    </div>
  );
}
