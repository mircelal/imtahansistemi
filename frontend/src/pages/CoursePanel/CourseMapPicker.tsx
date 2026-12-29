import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";
import { api } from "../../api/client";

export type CourseCoords = { latitude: number | null; longitude: number | null };

export async function getCourseCoords(courseId: number) {
  const { data } = await api.get<CourseCoords>(`/api/courses/${courseId}/coordinates`);
  return data;
}

export async function saveCourseCoords(courseId: number, coords: CourseCoords) {
  await api.put(`/api/courses/${courseId}/coordinates`, coords);
}

const pin = L.divIcon({
  className: "",
  iconSize: [28, 28],
  iconAnchor: [14, 30],
  html: '<div style="width:28px;height:28px;border-radius:50% 50% 50% 0;transform:rotate(-45deg);background:#ff3b30;border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.4)"></div>',
});

type Props = {
  value: CourseCoords;
  disabled?: boolean;
  onChange: (next: CourseCoords) => void;
};

export default function CourseMapPicker({ value, disabled, onChange }: Props) {
  const boxRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markerRef = useRef<L.Marker | null>(null);
  const pickRef = useRef<(p: L.LatLng) => void>(() => {});
  const [query, setQuery] = useState("");
  const [note, setNote] = useState<string | null>(null);

  pickRef.current = (p) => {
    if (disabled) return;
    const w = p.wrap();
    setNote(null);
    onChange({ latitude: Number(w.lat.toFixed(6)), longitude: Number(w.lng.toFixed(6)) });
  };

  const { latitude, longitude } = value;
  const hasPin = latitude != null && longitude != null;

  useEffect(() => {
    if (!boxRef.current) return;
    const map = L.map(boxRef.current, { scrollWheelZoom: false });
    map.setView([40.4093, 49.8671], 11);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a>',
    }).addTo(map);
    map.on("click", (e: L.LeafletMouseEvent) => pickRef.current(e.latlng));
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (latitude == null || longitude == null) {
      markerRef.current?.remove();
      markerRef.current = null;
      return;
    }
    if (markerRef.current) {
      markerRef.current.setLatLng([latitude, longitude]);
      return;
    }
    const marker = L.marker([latitude, longitude], { icon: pin, draggable: true }).addTo(map);
    marker.on("dragend", () => pickRef.current(marker.getLatLng()));
    markerRef.current = marker;
    if (!map.getBounds().contains([latitude, longitude]) || map.getZoom() < 12) {
      map.setView([latitude, longitude], 16);
    }
  }, [latitude, longitude]);

  async function search() {
    const q = query.trim();
    if (!q) return;
    setNote("Axtarılır…");
    try {
      const params = new URLSearchParams({ q, format: "json", limit: "1", countrycodes: "az" });
      const res = await fetch(`https://nominatim.openstreetmap.org/search?${params}`);
      const rows = (await res.json()) as { lat: string; lon: string }[];
      if (!rows[0]) {
        setNote("Yer tapılmadı.");
        return;
      }
      mapRef.current?.setView([Number(rows[0].lat), Number(rows[0].lon)], 15);
      setNote(null);
    } catch {
      setNote("Axtarış alınmadı.");
    }
  }

  function locateMe() {
    if (!navigator.geolocation) {
      setNote("Brauzer yeri müəyyən edə bilmir.");
      return;
    }
    setNote("Yer axtarılır…");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const p = L.latLng(pos.coords.latitude, pos.coords.longitude);
        mapRef.current?.setView(p, 17);
        pickRef.current(p);
      },
      () => setNote("Yer müəyyən edilmədi. Xəritədə özünüz seçin."),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  const linkClass = "min-h-9 text-[14px] font-medium text-[#007aff] disabled:opacity-50";

  return (
    <div className="space-y-2">
      <span className="block text-[13px] font-medium text-[#6e6e73]">Xəritədə yer</span>
      <div className="flex items-center gap-3">
        <input
          className="min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
          placeholder="Şəhər və ya ünvan axtar"
          aria-label="Xəritədə axtar"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              void search();
            }
          }}
        />
        <button type="button" className={linkClass} onClick={() => void search()}>
          Axtar
        </button>
      </div>
      <div ref={boxRef} className="relative z-0 h-72 w-full overflow-hidden rounded-[12px]" />
      <p className="text-[13px] text-[#6e6e73]">
        {note ?? (hasPin ? "Yer seçildi. İşarəni sürüşdürə bilərsiniz." : "Kursun yerinə xəritədə toxunun.")}
      </p>
      <div className="flex gap-4">
        <button type="button" className={linkClass} disabled={disabled} onClick={locateMe}>
          Olduğum yeri seç
        </button>
        {hasPin ? (
          <button
            type="button"
            className="min-h-9 text-[14px] font-medium text-[#6e6e73] disabled:opacity-50"
            disabled={disabled}
            onClick={() => onChange({ latitude: null, longitude: null })}
          >
            İşarəni sil
          </button>
        ) : null}
      </div>
    </div>
  );
}
