import 'dart:io';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:student_app/core/repositories.dart';

/// Pending deep-link from notification tap (e.g. `/results/12`).
final pendingNotificationRouteProvider = StateProvider<String?>((ref) => null);

@pragma('vm:entry-point')
Future<void> firebaseMessagingBackgroundHandler(RemoteMessage message) async {
  try {
    await Firebase.initializeApp();
  } catch (_) {}
}

class PushService {
  PushService._();

  static final FlutterLocalNotificationsPlugin _local = FlutterLocalNotificationsPlugin();
  static bool fcmReady = false;
  static String? currentToken;
  static ProviderContainer? _container;

  static void bindContainer(ProviderContainer container) {
    _container = container;
  }

  static Future<void> init() async {
    if (kIsWeb) return;
    if (!(Platform.isAndroid || Platform.isIOS)) return;

    try {
      await Firebase.initializeApp();
      fcmReady = true;
    } catch (e) {
      debugPrint('Firebase init skipped (configure google-services / FlutterFire): $e');
      return;
    }

    FirebaseMessaging.onBackgroundMessage(firebaseMessagingBackgroundHandler);

    const androidInit = AndroidInitializationSettings('@mipmap/ic_launcher');
    const iosInit = DarwinInitializationSettings();
    await _local.initialize(
      settings: const InitializationSettings(android: androidInit, iOS: iosInit),
      onDidReceiveNotificationResponse: (resp) {
        final route = resp.payload;
        if (route != null && route.isNotEmpty) {
          _container?.read(pendingNotificationRouteProvider.notifier).state = route;
        }
      },
    );

    final messaging = FirebaseMessaging.instance;
    await messaging.requestPermission(alert: true, badge: true, sound: true);
    await messaging.setForegroundNotificationPresentationOptions(
      alert: true,
      badge: true,
      sound: true,
    );

    FirebaseMessaging.onMessage.listen(_showForeground);
    FirebaseMessaging.onMessageOpenedApp.listen(_handleOpen);
    final initial = await messaging.getInitialMessage();
    if (initial != null) {
      _handleOpen(initial);
    }

    messaging.onTokenRefresh.listen((token) async {
      currentToken = token;
      await _registerWithBackend(token);
    });
  }

  static Future<void> syncAfterLogin() async {
    if (!fcmReady) return;
    try {
      final token = await FirebaseMessaging.instance.getToken();
      if (token == null || token.isEmpty) return;
      currentToken = token;
      await _registerWithBackend(token);
    } catch (e) {
      debugPrint('FCM token sync failed: $e');
    }
  }

  static Future<void> unregisterOnLogout() async {
    final token = currentToken;
    if (token == null || token.isEmpty) return;
    try {
      final container = _container;
      if (container == null) return;
      await container.read(portalRepositoryProvider).unregisterDevice(pushToken: token);
    } catch (e) {
      debugPrint('FCM unregister failed: $e');
    }
  }

  static Future<void> _registerWithBackend(String token) async {
    final container = _container;
    if (container == null) return;
    final platform = Platform.isIOS ? 'ios' : 'android';
    try {
      await container.read(portalRepositoryProvider).registerDevice(
            platform: platform,
            pushToken: token,
          );
    } catch (e) {
      debugPrint('registerDevice failed: $e');
    }
  }

  static void _handleOpen(RemoteMessage message) {
    final route = _routeFromData(message.data);
    if (route != null) {
      _container?.read(pendingNotificationRouteProvider.notifier).state = route;
    }
  }

  static String? _routeFromData(Map<String, dynamic> data) {
    final route = data['route']?.toString();
    if (route != null && route.startsWith('/')) return route;
    final kind = data['kind']?.toString();
    if (kind == 'result') {
      final examId = data['exam_id']?.toString();
      if (examId != null) return '/results/$examId';
    }
    if (kind == 'exam') {
      final examId = data['exam_id']?.toString();
      if (examId != null) return '/exams/$examId/online';
      return '/exams';
    }
    if (kind == 'news' || kind == 'promo' || kind == 'broadcast') {
      final postId = data['post_id']?.toString();
      if (postId != null) return '/home/feed/$postId';
      return '/home';
    }
    if (kind == 'ticket') return '/tickets';
    return null;
  }

  static Future<void> _showForeground(RemoteMessage message) async {
    final n = message.notification;
    final title = n?.title ?? message.data['title']?.toString() ?? 'Bildiriş';
    final body = n?.body ?? message.data['body']?.toString() ?? '';
    final route = _routeFromData(message.data) ?? '';
    const android = AndroidNotificationDetails(
      'bilik_push',
      'bilgi bildirişləri',
      channelDescription: 'Nəticə, xəbər və elan bildirişləri',
      importance: Importance.high,
      priority: Priority.high,
    );
    await _local.show(
      id: message.hashCode,
      title: title,
      body: body,
      notificationDetails: const NotificationDetails(
        android: android,
        iOS: DarwinNotificationDetails(),
      ),
      payload: route,
    );
  }
}
