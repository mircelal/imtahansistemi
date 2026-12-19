import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/design/app_icons.dart';
import 'package:student_app/design/theme.dart';

/// Shared scaffold key so nested screens can open the parent drawer.
final studentShellScaffoldKey = GlobalKey<ScaffoldState>();

/// Active tab root for the student shell (`/home`, `/exams`, …).
String studentTabRoot(BuildContext context) {
  final path = GoRouterState.of(context).uri.path;
  for (final root in const ['/exams', '/map', '/tickets', '/results', '/home']) {
    if (path == root || path.startsWith('$root/')) return root;
  }
  return '/home';
}

/// N3 marketplace routes live under the exams tab.
const examMarketPath = '/exams/exam-market';

void pushStudentProfile(BuildContext context) {
  context.push('${studentTabRoot(context)}/profile');
}

void pushStudentAbout(BuildContext context) {
  context.push('${studentTabRoot(context)}/about');
}

void pushStudentFeed(BuildContext context, int id) {
  context.push('/home/feed/$id');
}

/// Detail pages — Apple-style chevron back; bottom tab bar stays via shell nesting.
PreferredSizeWidget studentDetailAppBar(
  BuildContext context,
  String title, {
  List<Widget>? actions,
}) {
  final c = AppPalette.of(context);
  return AppBar(
    title: Text(title, maxLines: 1, overflow: TextOverflow.ellipsis),
    automaticallyImplyLeading: false,
    leading: IconButton(
      tooltip: 'Geri',
      icon: Icon(AppIcons.back, size: 20, color: c.ink),
      onPressed: () {
        if (context.canPop()) {
          context.pop();
        } else {
          context.go(studentTabRoot(context));
        }
      },
    ),
    actions: actions,
  );
}

Widget studentBackOrMenuLeading(BuildContext context) {
  final c = AppPalette.of(context);
  final canPop = context.canPop();
  return IconButton(
    tooltip: canPop ? 'Geri' : 'Menyu',
    icon: Icon(
      canPop ? AppIcons.back : AppIcons.menu,
      size: canPop ? 20 : 22,
      color: c.ink,
    ),
    onPressed: () {
      if (canPop) {
        context.pop();
        return;
      }
      studentShellScaffoldKey.currentState?.openDrawer();
    },
  );
}
