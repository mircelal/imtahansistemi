import type { UserActivityCategory, UserActivityItem } from "../api/users";
import { getRoleLabel } from "../design/tokens";
import { formatDateTime } from "../utils/dateFormat";
import EmptyState from "./ui/EmptyState";

const CATEGORY_OPTIONS: { key: UserActivityCategory | "all"; label: string }[] = [
  { key: "all", label: "Hamısı" },
  { key: "auth", label: "Girişlər" },
  { key: "sale", label: "Bilet satışı" },
  { key: "checkin", label: "QR yoxlama" },
  { key: "scan", label: "Skan" },
  { key: "booklet", label: "Kitabça" },
  { key: "exam", label: "İmtahan" },
];

const CATEGORY_STYLE: Record<UserActivityCategory, { label: string; cls: string }> = {
  auth: { label: "Giriş", cls: "bg-[#e8e8ed] text-[#1d1d1f]" },
  sale: { label: "Satış", cls: "bg-[#e8f8ee] text-[#248a3d]" },
  checkin: { label: "QR giriş", cls: "bg-[#e8f2ff] text-[#007aff]" },
  scan: { label: "Skan", cls: "bg-[#f3e8ff] text-[#7c3aed]" },
  booklet: { label: "Kitabça", cls: "bg-[#fff4e5] text-[#b45309]" },
  exam: { label: "İmtahan", cls: "bg-[#fce7f3] text-[#be185d]" },
};

type Props = {
  items: UserActivityItem[];
  isLoading: boolean;
  category: UserActivityCategory | "all";
  onCategoryChange: (next: UserActivityCategory | "all") => void;
  showUser?: boolean;
};

export default function UserActivityTimeline({
  items,
  isLoading,
  category,
  onCategoryChange,
  showUser = false,
}: Props) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-1.5">
        {CATEGORY_OPTIONS.map((opt) => {
          const active = category === opt.key;
          return (
            <button
              key={opt.key}
              type="button"
              onClick={() => onCategoryChange(opt.key)}
              className={`min-h-9 rounded-full px-3.5 text-[13px] font-semibold transition ${
                active
                  ? "bg-[#007aff] text-white"
                  : "bg-[#e8e8ed] text-[#6e6e73] hover:text-[#1d1d1f]"
              }`}
            >
              {opt.label}
            </button>
          );
        })}
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-14 animate-pulse rounded-[12px] bg-[#e8e8ed]" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          title="Fəaliyyət tapılmadı"
          description="Seçilmiş tarix aralığında və filtrdə qeydə alınmış hərəkət yoxdur."
        />
      ) : (
        <div className="divide-y divide-[rgb(60_60_67/0.12)] overflow-hidden rounded-[16px] bg-white ring-1 ring-black/[0.06]">
          {items.map((item) => {
            const st = CATEGORY_STYLE[item.category] ?? CATEGORY_STYLE.auth;
            return (
              <div key={item.id} className="flex flex-wrap items-start justify-between gap-3 px-4 py-3.5">
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${st.cls}`}>
                      {st.label}
                    </span>
                    <span className="text-[15px] font-semibold text-[#1d1d1f]">{item.title}</span>
                    {showUser && item.user_name ? (
                      <span className="text-[13px] font-medium text-[#007aff]">
                        {item.user_name}
                        {item.user_role ? ` (${getRoleLabel(item.user_role)})` : ""}
                      </span>
                    ) : null}
                  </div>
                  <p className="text-[13px] text-[#6e6e73]">
                    {item.detail}
                    {item.course_name ? ` · ${item.course_name}` : ""}
                    {item.ip_address ? ` · IP: ${item.ip_address}` : ""}
                  </p>
                </div>
                <span className="shrink-0 whitespace-nowrap text-[12px] tabular-nums text-[#86868b]">
                  {formatDateTime(item.created_at)}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
