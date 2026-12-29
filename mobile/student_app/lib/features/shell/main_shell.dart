import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:student_app/features/auth/auth_controller.dart';
import 'package:student_app/design/app_icons.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/profile/study_fields.dart';
import 'package:student_app/features/shell/student_drawer.dart';
import 'package:student_app/features/shell/student_nav.dart';

class MainShell extends StatelessWidget {
  const MainShell({super.key, required this.shell});
  final StatefulNavigationShell shell;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      key: studentShellScaffoldKey,
      drawer: const StudentDrawer(),
      body: StudyPrompt(child: shell),
      bottomNavigationBar: NavigationBar(
        selectedIndex: shell.currentIndex,
        onDestinationSelected: (index) {
          // Kursun yeni təsdiqlədiyi biletlər görünsün.
          if (index == 5) ProviderScope.containerOf(context, listen: false).invalidate(profileProvider);

          // Apple: tap active tab → jump to that tab’s root.
          shell.goBranch(
            index,
            initialLocation: index == shell.currentIndex,
          );
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(AppIcons.home),
            selectedIcon: Icon(AppIcons.homeFill),
            label: 'Kabinet',
          ),
          NavigationDestination(
            icon: Icon(AppIcons.exams),
            selectedIcon: Icon(AppIcons.examsFill),
            label: 'İmtahanlar',
          ),
          NavigationDestination(
            icon: Icon(AppIcons.online),
            selectedIcon: Icon(AppIcons.onlineFill),
            label: 'Onlayn',
          ),
          NavigationDestination(
            icon: Icon(AppIcons.selfCheck),
            selectedIcon: Icon(AppIcons.selfCheckFill),
            label: 'Yoxlama',
          ),
          NavigationDestination(
            icon: Icon(AppIcons.map),
            selectedIcon: Icon(AppIcons.mapFill),
            label: 'Xəritə',
          ),
          NavigationDestination(
            icon: Icon(AppIcons.tickets),
            selectedIcon: Icon(AppIcons.ticketsFill),
            label: 'Biletlər',
          ),
          NavigationDestination(
            icon: Icon(AppIcons.results),
            selectedIcon: Icon(AppIcons.resultsFill),
            label: 'Nəticələr',
          ),
        ],
      ),
    );
  }
}

PreferredSizeWidget studentAppBar(BuildContext context, String title, {List<Widget>? actions}) {
  final c = AppPalette.of(context);
  final canPop = context.canPop();
  return AppBar(
    title: Text(
      title,
      style: Theme.of(context).textTheme.titleMedium?.copyWith(color: c.ink),
    ),
    automaticallyImplyLeading: false,
    leading: IconButton(
      tooltip: canPop ? 'Geri' : 'Menyu',
      style: IconButton.styleFrom(
        foregroundColor: c.ink,
        backgroundColor: canPop ? c.card : Colors.transparent,
        side: canPop ? BorderSide(color: c.line.withValues(alpha: 0.9)) : BorderSide.none,
      ),
      icon: Icon(
        canPop ? AppIcons.back : AppIcons.menu,
        size: canPop ? 20 : 22,
      ),
      onPressed: () {
        if (canPop) {
          context.pop();
          return;
        }
        studentShellScaffoldKey.currentState?.openDrawer();
      },
    ),
    actions: [
      ...?actions,
      Padding(
        padding: const EdgeInsets.only(right: 8),
        child: IconButton(
          tooltip: 'Profil',
          onPressed: () => pushStudentProfile(context),
          icon: Container(
            width: 34,
            height: 34,
            decoration: BoxDecoration(
              color: c.brandSoft,
              shape: BoxShape.circle,
              border: Border.all(color: c.line.withValues(alpha: 0.85)),
            ),
            child: Icon(AppIcons.profileFill, size: 18, color: c.brand),
          ),
        ),
      ),
    ],
  );
}
