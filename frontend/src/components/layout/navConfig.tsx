import type { ReactNode } from "react";
import {
  IconBank,
  IconBook,
  IconChart,
  IconDoc,
  IconHome,
  IconLayout,
  IconProfile,
  IconQr,
  IconScan,
  IconSliders,
  IconStudent,
  IconTicket,
  IconUsers
} from "../icons";

export type NavItem = {
  to: string;
  end?: boolean;
  label: string;
  icon: ReactNode;
};

export type NavGroup = {
  id: string;
  label: string;
  items: NavItem[];
};

export const teacherNavGroups: NavGroup[] = [
  {
    id: "main",
    label: "Müəllim paneli",
    items: [{ to: "/yoxlama", label: "Yoxlama", icon: <IconDoc className="shrink-0" /> }]
  }
];

export const studentNavGroups: NavGroup[] = [
  {
    id: "main",
    label: "Şagird kabineti",
    items: [
      { to: "/", end: true, label: "Kabinet", icon: <IconHome className="shrink-0" /> },
      { to: "/profil", label: "Profil və inkişaf", icon: <IconProfile className="shrink-0" /> },
      { to: "/bonuslar", label: "Bonuslar", icon: <IconBook className="shrink-0" /> }
    ]
  }
];

export const staffMainNavItems: NavItem[] = [
  { to: "/", end: true, label: "İdarə paneli", icon: <IconHome className="shrink-0" /> },
  { to: "/courses", label: "Kurslar", icon: <IconBook className="shrink-0" /> },
  { to: "/students", label: "Şagirdlər", icon: <IconStudent className="shrink-0" /> },
  { to: "/?tab=satish", label: "Bilet sat", icon: <IconTicket className="shrink-0" /> },
  { to: "/exams", label: "Cavablar", icon: <IconDoc className="shrink-0" /> },
];

/** AI ilə sual — Ana Bölmələr (admin) */
export const staffAiQuestionsItem: NavItem = {
  to: "/exams/yarat?intent=questions",
  label: "AI ilə sual yarat",
  icon: <IconBank className="shrink-0" />,
};

export const staffToolsNavItems: NavItem[] = [
  { to: "/scan", label: "Skan", icon: <IconScan className="shrink-0" /> },
  { to: "/reports", label: "Nəticələr", icon: <IconChart className="shrink-0" /> },
  { to: "/bilet-yoxla", label: "Bilet yoxla", icon: <IconQr className="shrink-0" /> },
  { to: "/exam-structure", label: "İmtahan quruluşu", icon: <IconSliders className="shrink-0" /> },
  { to: "/question-booklets", label: "Sual kitabçaları", icon: <IconBook className="shrink-0" /> },
  { to: "/sales-tools", label: "Satış", icon: <IconTicket className="shrink-0" /> },
  { to: "/exams/yarat?intent=online", label: "Online imtahan", icon: <IconDoc className="shrink-0" /> },
];

export const staffAnswerSheetItem: NavItem = {
  to: "/designer",
  label: "Cavab vərəqi",
  icon: <IconLayout className="shrink-0" />,
};

export const staffQuestionBankItem: NavItem = {
  to: "/question-bank",
  label: "Sual bazası",
  icon: <IconBank className="shrink-0" />
};

export const staffScoringProfilesItem: NavItem = {
  to: "/scoring-profiles",
  label: "Hesablama",
  icon: <IconSliders className="shrink-0" />,
};

export const staffEssayGradingItem: NavItem = {
  to: "/yoxlama",
  label: "Açıq sual yoxlaması",
  icon: <IconDoc className="shrink-0" />
};

export const adminBookletSalesNavItem: NavItem = {
  to: "/admin/booklet-sales",
  label: "PDF kitabça satışı",
  icon: <IconBook className="shrink-0" />,
};

export const adminExamSalesNavItem: NavItem = {
  to: "/admin/exam-sales",
  label: "B2C İmtahan Satışları",
  icon: <IconDoc className="shrink-0" />,
};

export const adminNavItems: NavItem[] = [
  { to: "/admin/users", label: "İstifadəçilər", icon: <IconUsers className="shrink-0" /> },
  { to: "/admin/content", label: "Xəbərlər və elanlar", icon: <IconDoc className="shrink-0" /> },
  { to: "/admin/notifications", label: "Push bildirişlər", icon: <IconDoc className="shrink-0" /> },
  { to: "/admin/bonuses", label: "Bonuslar", icon: <IconBook className="shrink-0" /> },
  { to: "/admin/finance", label: "Maliyyə", icon: <IconChart className="shrink-0" /> },
  { to: "/admin/ticket-sales", label: "Bilet satışları", icon: <IconDoc className="shrink-0" /> },
  { to: "/admin/settings", label: "Sistem ayarları", icon: <IconSliders className="shrink-0" /> }
];

export type StaffNavOptions = {
  bookletCourseSalesEnabled?: boolean;
  courseExamB2cSalesEnabled?: boolean;
};

export function getStaffNavGroups(
  role: string | undefined,
  options: StaffNavOptions = {},
): NavGroup[] {
  const tools =
    role === "operator"
      ? staffToolsNavItems.map((item) =>
          item.to === "/reports"
            ? { ...item, to: "/courses", label: "Nəticələr" }
            : item
        )
      : [...staffToolsNavItems];

  const groups: NavGroup[] = [
    { id: "main", label: "Ana Bölmələr", items: staffMainNavItems },
    { id: "tools", label: "Alətlər", items: tools }
  ];

  // Cavab vərəqi, Sual bazası və Hesablama yalnız platform (admin)
  if (role === "admin") {
    groups[0] = {
      ...groups[0]!,
      items: [...groups[0]!.items, staffAiQuestionsItem],
    };
    groups[1] = {
      ...groups[1]!,
      items: [
        ...groups[1]!.items,
        staffAnswerSheetItem,
        staffQuestionBankItem,
        staffScoringProfilesItem,
        staffEssayGradingItem,
      ],
    };
    let adminItems = [...adminNavItems];
    if (options.bookletCourseSalesEnabled || options.courseExamB2cSalesEnabled) {
      const beforeSettings = adminNavItems.slice(0, -1);
      const settings = adminNavItems[adminNavItems.length - 1]!;
      adminItems = [
        ...beforeSettings,
        ...(options.bookletCourseSalesEnabled ? [adminBookletSalesNavItem] : []),
        ...(options.courseExamB2cSalesEnabled ? [adminExamSalesNavItem] : []),
        settings,
      ];
    }
    groups.push({ id: "admin", label: "Admin Paneli", items: adminItems });
  } else if (role === "manager") {
    groups[1] = {
      ...groups[1]!,
      items: [...groups[1]!.items, staffEssayGradingItem],
    };
  }

  return groups;
}

export function getNavGroupsForRole(
  role: string | undefined,
  options: StaffNavOptions = {},
): NavGroup[] {
  if (role === "student") return studentNavGroups;
  if (role === "teacher") return teacherNavGroups;
  return getStaffNavGroups(role, options);
}
