import { useQuery } from "@tanstack/react-query";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { listMarketplaceCourseListings, listMarketplaceCourses, type MarketplaceCourse } from "../../../api/courseExamSales";
import { getPublicSettings } from "../../../api/settings";

const pin = (selected: boolean) =>
  L.divIcon({
    className: "",
    iconSize: selected ? [36, 36] : [28, 28],
    iconAnchor: selected ? [18, 18] : [14, 14],
    html: `<div style="width:${selected ? 36 : 28}px;height:${selected ? 36 : 28}px;border-radius:50%;background:${selected ? "#0B5F5C" : "#1D4E89"};border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.35)"></div>`,
  });

function placeOf(c: MarketplaceCourse) {
  return [c.address, c.region_name, c.area_name].filter(Boolean).join(" · ");
}

export default function StudentMapPage() {
  const boxRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markersRef = useRef<L.LayerGroup | null>(null);
  const [selected, setSelected] = useState<MarketplaceCourse | null>(null);
  const [me, setMe] = useState<{ lat: number; lng: number } | null>(null);
  const [locating, setLocating] = useState(false);

  const settings = useQuery({ queryKey: ["settings", "public"], queryFn: getPublicSettings });
  const enabled = Boolean(settings.data?.course_exam_b2c_sales_enabled);
  const courses = useQuery({
    queryKey: ["student-marketplace-courses", ""],
    queryFn: () => listMarketplaceCourses(),
    enabled,
  });
  const listings = useQuery({
    queryKey: ["student-marketplace-listings", selected?.course_id],
    queryFn: () => listMarketplaceCourseListings(selected!.course_id),
    enabled: selected != null,
  });

  const rows = courses.data ?? [];
  const pinned = rows.filter((c) => c.latitude != null && c.longitude != null);

  useEffect(() => {
    if (!boxRef.current || mapRef.current) return;
    const map = L.map(boxRef.current, { scrollWheelZoom: true }).setView([40.1431, 47.5769], 7);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a>',
    }).addTo(map);
    markersRef.current = L.layerGroup().addTo(map);
    map.on("click", () => setSelected(null));
    mapRef.current = map;
    const t = window.setTimeout(() => map.invalidateSize(), 80);
    return () => {
      window.clearTimeout(t);
      map.remove();
      mapRef.current = null;
      markersRef.current = null;
    };
  }, [enabled, courses.isLoading]);

  useEffect(() => {
    const map = mapRef.current;
    const group = markersRef.current;
    if (!map || !group) return;
    group.clearLayers();
    const points: L.LatLngExpression[] = [];
    for (const course of pinned) {
      const latlng: L.LatLngExpression = [course.latitude!, course.longitude!];
      points.push(latlng);
      const marker = L.marker(latlng, { icon: pin(selected?.course_id === course.course_id) });
      marker.on("click", (e) => {
        L.DomEvent.stopPropagation(e);
        setSelected(course);
      });
      marker.addTo(group);
    }
    if (me) {
      L.circleMarker([me.lat, me.lng], { radius: 8, color: "#fff", weight: 3, fillColor: "#1D4E89", fillOpacity: 1 }).addTo(group);
    }
    if (!selected && points.length > 1) map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 14 });
    else if (!selected && points.length === 1) map.setView(points[0], 13);
    map.invalidateSize();
  }, [courses.data, selected, me]);

  function locate() {
    if (!navigator.geolocation) return;
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocating(false);
        const next = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        setMe(next);
        mapRef.current?.setView([next.lat, next.lng], 14);
      },
      () => setLocating(false),
    );
  }

  if (settings.isLoading || (enabled && courses.isLoading)) {
    return <p className="p-6 text-sm text-[#5c6b6a]">Yüklənir…</p>;
  }
  if (!enabled) {
    return <p className="p-6 text-sm text-[#5c6b6a]">Kurs xəritəsi hazırda bağlıdır.</p>;
  }
  if (courses.isError) {
    return <p className="p-6 text-sm text-[#b42318]">Xəritə yüklənmədi.</p>;
  }

  const items = listings.data ?? [];
  const cheapest = items.length ? items.reduce((a, b) => (a.price_amount <= b.price_amount ? a : b)) : null;
  const info = !selected
    ? ""
    : listings.isLoading
      ? "Qiymət yüklənir…"
      : !items.length
        ? "Sinfinizə uyğun imtahan yoxdur"
        : items.length === 1
          ? `${cheapest!.exam_title} · ${cheapest!.price_amount} ${cheapest!.currency}`
          : `${items.length} imtahan · ${cheapest!.price_amount} ${cheapest!.currency}-dən`;

  return (
    <div className="relative h-[calc(100dvh-7.5rem)] w-full">
      <div ref={boxRef} className="h-full w-full" />
      <p className="pointer-events-none absolute left-14 right-3 top-3 z-[500] rounded-2xl bg-white/95 px-3 py-2 text-sm font-semibold text-[#14302e] shadow">
        {pinned.length ? `${pinned.length} kurs · işarəyə toxunun` : "Xəritədə hələ kurs yoxdur"}
        {rows.length > pinned.length ? ` · ${rows.length - pinned.length} kurs yalnız siyahıda` : ""}
      </p>
      <div className="absolute bottom-3 right-3 z-[500] flex flex-col items-end gap-2">
        <button type="button" onClick={locate} className="rounded-full bg-white px-3 py-2 text-sm font-semibold text-[#0B5F5C] shadow">
          {locating ? "…" : "Mənim yerim"}
        </button>
        <Link to="/kurs-imtahanlari" className="rounded-full bg-[#0B5F5C] px-3 py-2 text-sm font-semibold text-white shadow">
          Siyahı
        </Link>
        {selected ? (
          <div className="w-[min(92vw,360px)] rounded-[22px] bg-white p-4 shadow-lg">
            <div className="flex items-start justify-between gap-2">
              <p className="text-[16px] font-extrabold text-[#14302e]">{selected.course_name}</p>
              <button type="button" className="text-sm text-[#5c6b6a]" onClick={() => setSelected(null)}>
                Bağla
              </button>
            </div>
            {placeOf(selected) ? <p className="mt-1 text-[13px] text-[#5c6b6a]">{placeOf(selected)}</p> : null}
            <p className="mt-2 text-sm font-bold text-[#14302e]">{info}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Link to={`/kurs-imtahanlari?kurs=${selected.course_id}`} className="rounded-xl bg-[#0B5F5C] px-3 py-2 text-sm font-semibold text-white">
                Müraciət et
              </Link>
              <a
                href={`https://www.google.com/maps/dir/?api=1&destination=${selected.latitude},${selected.longitude}`}
                target="_blank"
                rel="noreferrer"
                className="rounded-xl border border-[#d7e3e2] px-3 py-2 text-sm font-semibold text-[#0B5F5C]"
              >
                Yol göstər
              </a>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
