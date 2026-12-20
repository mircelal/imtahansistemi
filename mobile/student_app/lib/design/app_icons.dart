import 'package:flutter/cupertino.dart';
import 'package:flutter/widgets.dart';

/// Apple-first icon tokens. Prefer Cupertino; fall back to refined Material rounded.
abstract final class AppIcons {
  // Tab bar
  static const home = CupertinoIcons.house;
  static const homeFill = CupertinoIcons.house_fill;
  static const exams = CupertinoIcons.book;
  static const examsFill = CupertinoIcons.book_fill;
  static const online = CupertinoIcons.device_laptop;
  static const onlineFill = CupertinoIcons.device_laptop;
  static const selfCheck = CupertinoIcons.camera_viewfinder;
  static const selfCheckFill = CupertinoIcons.camera_viewfinder;
  static const map = CupertinoIcons.map;
  static const mapFill = CupertinoIcons.map_fill;
  static const tickets = CupertinoIcons.ticket;
  static const ticketsFill = CupertinoIcons.ticket_fill;
  static const results = CupertinoIcons.chart_bar;
  static const resultsFill = CupertinoIcons.chart_bar_fill;

  // Chrome
  static const menu = CupertinoIcons.line_horizontal_3;
  static const back = CupertinoIcons.back;
  static const chevronRight = CupertinoIcons.chevron_right;
  static const profile = CupertinoIcons.person;
  static const profileFill = CupertinoIcons.person_fill;
  static const notifications = CupertinoIcons.bell;
  static const notificationsFill = CupertinoIcons.bell_fill;
  static const search = CupertinoIcons.search;
  static const close = CupertinoIcons.xmark;
  static const settings = CupertinoIcons.settings;
  static const info = CupertinoIcons.info;
  static const check = CupertinoIcons.checkmark;
  static const checkCircle = CupertinoIcons.checkmark_circle_fill;
  static const warning = CupertinoIcons.exclamationmark_triangle;
  static const lock = CupertinoIcons.lock;
  static const play = CupertinoIcons.play_fill;
  static const replay = CupertinoIcons.arrow_counterclockwise;
  static const flag = CupertinoIcons.flag;
  static const flagFill = CupertinoIcons.flag_fill;
  static const timer = CupertinoIcons.timer;
  static const place = CupertinoIcons.placemark;
  static const calendar = CupertinoIcons.calendar;
  static const payment = CupertinoIcons.creditcard;
  static const visibility = CupertinoIcons.eye;
  static const visibilityOff = CupertinoIcons.eye_slash;
  static const mail = CupertinoIcons.mail;
  static const personAdd = CupertinoIcons.person_badge_plus;
  static const share = CupertinoIcons.share;
  static const logout = CupertinoIcons.square_arrow_right;
  static const theme = CupertinoIcons.moon_stars;
  static const rocket = CupertinoIcons.rocket;
  static const shield = CupertinoIcons.shield;
  static const sparkles = CupertinoIcons.sparkles;

  /// Default chrome icon size (Apple toolbar optical size).
  static const double sizeToolbar = 22;
  static const double sizeTab = 25;
  static const double sizeInline = 18;
  static const double sizeHero = 28;
}

/// Thin wrapper so icon color/size stay consistent with the design system.
class AppIcon extends StatelessWidget {
  const AppIcon(
    this.icon, {
    super.key,
    this.size = AppIcons.sizeToolbar,
    this.color,
  });

  final IconData icon;
  final double size;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final theme = IconTheme.of(context);
    return Icon(icon, size: size, color: color ?? theme.color);
  }
}
