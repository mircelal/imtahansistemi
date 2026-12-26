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
  /** Kurs heyəti üçün admin icazəsi (courseMenu.ts). Yoxdursa həmişə görünür. */
  menuKey?: string;
  adminOnly?: boolean;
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
    items: [
      { to: "/yoxlama", label: "Yoxlama", icon: <IconDoc className="shrink-0" /> },
      { to: "/beyin", label: "Ümumi beyin", icon: <IconChart className="shrink-0" /> },
    ]
  }
];

export const studentNavGroups: NavGroup[] = [
  {
    id: "main",
    label: "Şagird kabineti",
    items: [
      { to: "/", end: true, label: "Kabinet", icon: <IconHome className="shrink-0" /> },
      { to: "/profil", label: "Profil və inkişaf", icon: <IconProfile className="shrink-0" /> },
      { to: "/bonuslar", label: "Bonuslar", icon: <IconBook className="shrink-0" /> },
      { to: "/sertifikatlar", label: "Sertifikatlarım", icon: <IconDoc className="shrink-0" /> },
      { to: "/beyin", label: "Ümumi beyin", icon: <IconChart className="shrink-0" /> }
    ]
  }
];

export const staffMainNavItems: NavItem[] = [
  { to: "/", end: true, label: "İdarə paneli", icon: <IconHome className="shrink-0" /> },
  { to: "/courses", label: "Kurslar", icon: <IconBook className="shrink-0" />, menuKey: "courses" },
  { to: "/students", label: "Şagirdlər", icon: <IconStudent className="shrink-0" />, menuKey: "students" },
  { to: "/?tab=satish", label: "Bilet sat", icon: <IconTicket className="shrink-0" />, menuKey: "ticket_sell" },
  { to: "/exams", label: "Cavablar", icon: <IconDoc className="shrink-0" />, menuKey: "answers" },
  { to: "/beyin", label: "Ümumi beyin", icon: <IconChart className="shrink-0" /> },
];

/** AI ilə sual — Ana Bölmələr (admin) */
export const staffAiQuestionsItem: NavItem = {
  to: "/exams/yarat?intent=questions",
  label: "AI ilə sual yarat",
  icon: <IconBank className="shrink-0" />,
  adminOnly: true,
};

export const staffToolsNavItems: NavItem[] = [
  { to: "/scan", label: "Skan", icon: <IconScan className="shrink-0" />, menuKey: "scan" },
  { to: "/reports", label: "Nəticələr", icon: <IconChart className="shrink-0" />, menuKey: "reports" },
  { to: "/bilet-yoxla", label: "Bilet yoxla", icon: <IconQr className="shrink-0" />, menuKey: "ticket_check" },
  {
    to: "/exam-structure",
    label: "Cavab kağızı quruluşu",
    icon: <IconSliders className="shrink-0" />,
    menuKey: "exam_structure",
  },
  {
    to: "/question-booklets",
    label: "Sual kitabçaları",
    icon: <IconBook className="shrink-0" />,
    menuKey: "question_booklets",
  },
  { to: "/sales-tools", label: "Satış", icon: <IconTicket className="shrink-0" />, menuKey: "sales" },
  { to: "/certificates", label: "Sertifikatlar", icon: <IconDoc className="shrink-0" />, menuKey: "certificates" },
  {
    to: "/exams/yarat?intent=online",
    label: "Online imtahan",
    icon: <IconDoc className="shrink-0" />,
    adminOnly: true,
  },
];

export const staffAnswerSheetItem: NavItem = {
  to: "/designer",
  label: "Cavab vərəqi",
  icon: <IconLayout className="shrink-0" />,
  menuKey: "answer_sheet",
};

export const staffQuestionBankItem: NavItem = {
  to: "/question-bank",
  label: "Sual bazası",
  icon: <IconBank className="shrink-0" />,
  menuKey: "question_bank",
};

export const staffScoringProfilesItem: NavItem = {
  to: "/scoring-profiles",
  label: "Hesablama",
  icon: <IconSliders className="shrink-0" />,
  menuKey: "scoring",
};

export const staffEssayGradingItem: NavItem = {
  to: "/yoxlama",
  label: "Açıq sual yoxlaması",
  icon: <IconDoc className="shrink-0" />,
  menuKey: "essay_grading",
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
  /** Menecer/operator: admin kursa açdığı menyular. Verilməyibsə köhnə standart menyu. */
  menuPermissions?: Set<string> | null;
};

export const managerOperatorsItem: NavItem = {
  to: "/operators",
  label: "Operatorlar",
  icon: <IconUsers className="shrink-0" />,
};

function courseStaffNavGroups(role: string, allowed: Set<string>): NavGroup[] {
  const visible = (item: NavItem) => !item.adminOnly && (!item.menuKey || allowed.has(item.menuKey));
  const tools = staffToolsNavItems.map((item) =>
    role === "operator" && item.to === "/reports" ? { ...item, to: "/courses" } : item,
  );
  const mainItems =
    role === "manager"
      ? staffMainNavItems
          .filter((item) => item.to !== "/courses" && visible(item))
          .reduce<NavItem[]>((acc, item, idx) => {
            acc.push(item);
            if (idx === 0) acc.push(managerOperatorsItem);
            return acc;
          }, [])
      : staffMainNavItems.filter(visible);
  return [
    { id: "main", label: "Ana Bölmələr", items: mainItems },
    {
      id: "tools",
      label: "Alətlər",
      items: [
        ...tools,
        staffQuestionBankItem,
        staffScoringProfilesItem,
        staffEssayGradingItem,
      ].filter(visible),
    },
  ].filter((group) => group.items.length > 0);
}

export function getStaffNavGroups(
  role: string | undefined,
  options: StaffNavOptions = {},
): NavGroup[] {
  if ((role === "manager" || role === "operator") && options.menuPermissions) {
    return courseStaffNavGroups(role, options.menuPermissions);
  }
  const tools =
    role === "operator"
      ? staffToolsNavItems.map((item) =>
          item.to === "/reports"
            ? { ...item, to: "/courses", label: "Nəticələr" }
            : item
        )
      : role === "admin"
        ? staffToolsNavItems.filter((item) => item.to !== "/question-booklets")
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
    groups[0] = {
      ...groups[0]!,
      items: groups[0]!.items.map((item) => (item.to === "/courses" ? managerOperatorsItem : item)),
    };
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
