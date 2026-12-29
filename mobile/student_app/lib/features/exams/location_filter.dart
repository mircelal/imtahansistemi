import 'package:latlong2/latlong.dart';
import 'package:student_app/core/models.dart';

typedef PlaceFilter = ({int? regionId, int? areaId});

/// Ərazilərin təxmini mərkəzləri (bölgə slug-ı ilə). Uyğunluq cihazda hesablanır.
const _areaCenters = <String, (String, LatLng)>{
  'yasamal': ('baki', LatLng(40.3886, 49.8131)),
  'nasimi': ('baki', LatLng(40.3895, 49.8420)),
  'narimanov': ('baki', LatLng(40.4035, 49.8705)),
  'xetai': ('baki', LatLng(40.3820, 49.9530)),
  'sabail': ('baki', LatLng(40.3550, 49.8350)),
  'bineqedi': ('baki', LatLng(40.4650, 49.8270)),
  'suraxani': ('baki', LatLng(40.4210, 50.0100)),
  'sabuncu': ('baki', LatLng(40.4425, 49.9480)),
  'qaradag': ('baki', LatLng(40.3260, 49.7300)),
  'pirallahi': ('baki', LatLng(40.4700, 50.3250)),
  'sumqayit': ('absheron-xizi', LatLng(40.5897, 49.6686)),
  'xirdalan': ('absheron-xizi', LatLng(40.4481, 49.7550)),
  'gence': ('gence-daskesen', LatLng(40.6828, 46.3606)),
  'naxcivan-seher': ('naxcivan', LatLng(39.2089, 45.4122)),
};

double _km(LatLng a, LatLng b) => const Distance().as(LengthUnit.Meter, a, b) / 1000;

/// GPS-ə ən yaxın bölgə və (15 km daxilindədirsə) ərazi.
Future<PlaceFilter?> matchLocation(
  LatLng me,
  List<Region> regions,
  Future<List<Area>> Function(int regionId) loadAreas,
) async {
  final bySlug = {for (final r in regions) r.slug: r};
  Region? best;
  String? areaSlug;
  var bestKm = 150.0;

  for (final e in _areaCenters.entries) {
    final region = bySlug[e.value.$1];
    if (region == null) continue;
    final km = _km(me, e.value.$2);
    if (km < bestKm) (best, areaSlug, bestKm) = (region, e.key, km);
  }
  final covered = {for (final v in _areaCenters.values) v.$1};
  for (final r in regions) {
    if (r.slug == 'diger' || covered.contains(r.slug) || r.latitude == null || r.longitude == null) continue;
    final km = _km(me, LatLng(r.latitude!, r.longitude!));
    if (km < bestKm) (best, areaSlug, bestKm) = (r, null, km);
  }
  if (best == null) return null;
  if (areaSlug == null || bestKm > 15) return (regionId: best.id, areaId: null);
  final areas = await loadAreas(best.id);
  return (regionId: best.id, areaId: areas.where((a) => a.slug == areaSlug).firstOrNull?.id);
}
