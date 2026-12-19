import { useQuery } from "@tanstack/react-query";
import { listAreas, listRegions } from "../../api/regions";

const fieldClass =
  "min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

type Props = {
  regionId: number | "";
  areaId: number | "";
  disabled?: boolean;
  onRegionChange: (id: number | "") => void;
  onAreaChange: (id: number | "") => void;
};

export default function CourseLocationFields({
  regionId,
  areaId,
  disabled,
  onRegionChange,
  onAreaChange,
}: Props) {
  const regionsQ = useQuery({ queryKey: ["regions"], queryFn: listRegions });
  const areasQ = useQuery({
    queryKey: ["areas", regionId],
    queryFn: () => listAreas(Number(regionId)),
    enabled: regionId !== "",
  });

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="block">
        <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Bölgə</span>
        <select
          className={fieldClass}
          disabled={disabled || regionsQ.isLoading}
          value={regionId === "" ? "" : String(regionId)}
          onChange={(e) => {
            const v = e.target.value ? Number(e.target.value) : "";
            onRegionChange(v);
            onAreaChange("");
          }}
        >
          <option value="">Seçilməyib</option>
          {(regionsQ.data ?? []).map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </select>
      </label>
      <label className="block">
        <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Ərazi</span>
        <select
          className={fieldClass}
          disabled={disabled || regionId === "" || areasQ.isLoading}
          value={areaId === "" ? "" : String(areaId)}
          onChange={(e) => onAreaChange(e.target.value ? Number(e.target.value) : "")}
        >
          <option value="">Seçilməyib</option>
          {(areasQ.data ?? []).map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
