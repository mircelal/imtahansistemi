import 'dart:io';

import 'package:flutter/services.dart';

/// Android screen pinning (lock task) for the online exam player.
/// iOS has no public Guided Access API — calls are no-ops there.
class ExamLock {
  ExamLock._();

  static const MethodChannel _channel =
      MethodChannel('az.imtahansistemi.student_app/exam_lock');

  static Future<void> start() async {
    if (!Platform.isAndroid) return;
    try {
      await _channel.invokeMethod('startLock');
    } catch (_) {}
  }

  static Future<void> stop() async {
    if (!Platform.isAndroid) return;
    try {
      await _channel.invokeMethod('stopLock');
    } catch (_) {}
  }
}
