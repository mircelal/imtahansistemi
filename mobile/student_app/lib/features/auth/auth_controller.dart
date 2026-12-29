import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/location_service.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/core/push_service.dart';
import 'package:student_app/core/repositories.dart';

final authStateProvider = AsyncNotifierProvider<AuthController, UserMe?>(AuthController.new);

class AuthController extends AsyncNotifier<UserMe?> {
  @override
  Future<UserMe?> build() async {
    final auth = ref.read(authRepositoryProvider);
    if (!await auth.hasSession()) return null;
    try {
      final user = await auth.me();
      if (user.role == 'student') {
        // ignore: unawaited_futures
        PushService.syncAfterLogin();
      }
      return user;
    } catch (e) {
      debugPrint('Session restore failed: $e');
      await auth.logout();
      return null;
    }
  }

  /// Returns signed-in user or throws with a readable message.
  Future<UserMe> login({String? email, String? finCode, required String password}) async {
    state = const AsyncLoading();
    try {
      await ref.read(authRepositoryProvider).login(
            email: email,
            finCode: finCode,
            password: password,
          );
      final user = await ref.read(authRepositoryProvider).me();
      const allowed = {'student', 'operator', 'admin', 'manager'};
      if (!allowed.contains(user.role)) {
        await ref.read(authRepositoryProvider).logout();
        throw Exception('Bu hesab mobil tətbiqə uyğun deyil');
      }
      state = AsyncData(user);
      if (user.role == 'student') {
        await PushService.syncAfterLogin();
      }
      return user;
    } catch (e, st) {
      state = AsyncError(e, st);
      throw Exception(apiErrorMessage(e, fallback: 'Giriş alınmadı'));
    }
  }

  Future<UserMe> register({
    required String finCode,
    required String fullName,
    String? email,
    int? preferredRegionId,
    int? preferredAreaId,
    int? gradeLevel,
    String? languageSection,
    // Router yönləndirmədən əvvəl iş nömrəsini göstərmək üçün.
    Future<void> Function(String workNumber)? onWorkNumber,
  }) async {
    state = const AsyncLoading();
    try {
      final workNumber = await ref.read(authRepositoryProvider).register(
            finCode: finCode,
            fullName: fullName,
            email: email,
            preferredRegionId: preferredRegionId,
            preferredAreaId: preferredAreaId,
            gradeLevel: gradeLevel,
            languageSection: languageSection,
          );
      final user = await ref.read(authRepositoryProvider).me();
      if (workNumber != null && onWorkNumber != null) await onWorkNumber(workNumber);
      state = AsyncData(user);
      if (user.role == 'student') {
        await PushService.syncAfterLogin();
      }
      return user;
    } catch (e, st) {
      state = AsyncError(e, st);
      throw Exception(apiErrorMessage(e, fallback: 'Qeydiyyat alınmadı'));
    }
  }

  Future<void> logout() async {
    await PushService.unregisterOnLogout();
    await ref.read(authRepositoryProvider).logout();
    state = const AsyncData(null);
  }

  Future<void> deleteAccount() async {
    await ref.read(authRepositoryProvider).deleteAccount();
    state = const AsyncData(null);
  }

  /// Optimistic update after avatar upload — avoids invalidate/loading flash.
  void markAvatarUploaded() {
    final user = state.asData?.value;
    if (user == null) return;
    state = AsyncData(user.copyWith(hasAvatar: true));
  }

  /// Refresh `/me` without clearing current user (no loading spinner).
  Future<void> refreshUserQuietly() async {
    if (!await ref.read(authRepositoryProvider).hasSession()) return;
    try {
      final user = await ref.read(authRepositoryProvider).me();
      state = AsyncData(user);
    } catch (_) {}
  }
}

final filterRegionProvider = StateProvider<int?>((ref) => null);
final filterAreaProvider = StateProvider<int?>((ref) => null);
final useNearMeProvider = StateProvider<bool>((ref) => false);
/// Kabinetdən «Yaxınımda» ilə gələndə ərazi filtri tətbiq olunmur.
final nearMeEntryProvider = StateProvider<bool>((ref) => false);
final userLocationProvider = FutureProvider((ref) async {
  return LocationService().currentPosition();
});

final regionsProvider = FutureProvider((ref) => ref.read(catalogRepositoryProvider).regions());

final areasProvider = FutureProvider.family<List<Area>, int>((ref, regionId) {
  return ref.read(catalogRepositoryProvider).areas(regionId);
});

/// Sinif və ya bölmə dəyişəndə artır; ondan asılı siyahılar yenilənir.
final studyRevisionProvider = StateProvider<int>((ref) => 0);

final examsProvider = FutureProvider((ref) async {
  ref.watch(studyRevisionProvider);
  final regionId = ref.watch(filterRegionProvider);
  final areaId = ref.watch(filterAreaProvider);
  final nearMe = ref.watch(useNearMeProvider);
  double? lat;
  double? lng;
  if (nearMe) {
    final pos = await ref.watch(userLocationProvider.future);
    lat = pos?.latitude;
    lng = pos?.longitude;
  }
  return ref.read(catalogRepositoryProvider).exams(
        regionId: regionId,
        areaId: areaId,
        nearLat: lat,
        nearLng: lng,
        radiusKm: nearMe ? 80 : null,
      );
});

final seasonRatingProvider = FutureProvider((ref) async {
  await ref.watch(profileProvider.future);
  return ref.read(portalRepositoryProvider).seasonRating();
});

final profileProvider = FutureProvider((ref) async {
  final auth = ref.watch(authStateProvider);
  final user = auth.asData?.value;
  if (user == null) {
    throw StateError('Not authenticated');
  }
  return ref.read(portalRepositoryProvider).profile();
});
