import { PERMISSIONS, type PermissionCode } from "@/lib/permissions/codes";

/**
 * 开发期静态菜单配置。
 *
 * 注意：这里只描述"页面需要什么权限"，不代表任何用户已经获得该权限；
 * 真实可见性由 PermissionProvider 根据 GET /api/v1/me/permissions 的结果决定。
 * 后续接入真实菜单接口后，本文件应被服务端菜单结果替换。
 */

export interface NavItem {
  href: string;
  label: string;
  description?: string;
  /** 未声明权限的入口对所有已加载页面可见（如工作台）。 */
  permission?: PermissionCode;
}

export interface NavSection {
  id: string;
  label: string;
  items: readonly NavItem[];
}

export const NAV_DEVELOPMENT_NOTICE =
  "菜单为开发期静态配置；未取得权限数据时，受保护入口默认拒绝访问。";

export const NAV_SECTIONS: readonly NavSection[] = [
  {
    id: "overview",
    label: "概览",
    items: [{ href: "/dashboard", label: "工作台", description: "系统与权限状态" }],
  },
  {
    id: "core",
    label: "基础业务",
    items: [
      {
        href: "/projects",
        label: "项目管理",
        permission: "core:project:read",
        description: "项目台账与项目范围",
      },
      {
        href: "/organization/users",
        label: "用户管理",
        permission: "core:user:read",
        description: "用户账号",
      },
      {
        href: "/organization/roles",
        label: "角色管理",
        permission: "core:role:read",
        description: "角色与权限点",
      },
      {
        href: "/organization/members",
        label: "项目成员",
        permission: "core:member:read",
        description: "项目成员与任职",
      },
    ],
  },
  {
    id: "business",
    label: "业务模块",
    items: [
      {
        href: "/progress",
        label: "工程进度",
        permission: "progress:task:read",
        description: "任务、WBS 与基线",
      },
      {
        href: "/schedule",
        label: "施工计划",
        permission: PERMISSIONS.SCHEDULE_VIEW,
        description: "计划、逻辑关系、关键线路、基准、偏差与变更",
      },
      {
        href: "/cost",
        label: "工程成本",
        permission: "cost:actual_cost:read",
        description: "成本归集与挣值",
      },
      {
        href: "/procurement",
        label: "采购管理",
        permission: "procurement:req:read",
        description: "请购、询价与订单",
      },
      {
        href: "/materials",
        label: "物料管理",
        permission: "material:stock:read",
        description: "库存与领料",
      },
      {
        href: "/logistics",
        label: "后勤管理",
        permission: "logistics:site_diary:read",
        description: "机械、交付与现场",
      },
      {
        href: "/quality",
        label: "质量管理",
        permission: "quality:lot:read",
        description: "标准、检验批与整改闭环",
      },
      {
        href: "/safety",
        label: "安全管理",
        permission: "safety:risk:read",
        description: "风险辨识、隐患整改与安全档案",
      },
      {
        href: "/equipment",
        label: "设备管理",
        permission: "equipment:asset:read",
        description: "设备档案、进退场、检查保养与维修",
      },
      {
        href: "/subcontracts",
        label: "分包管理",
        permission: "cost:sub_contract:read",
        description: "分包合同、清单、变更、计量、付款、预警与评价",
      },
      {
        href: "/documents",
        label: "资料档案",
        permission: "document:record:read",
        description: "资料分类、目录、档案、版本、审批、收发文、借阅、归档、移交与统计",
      },
      {
        href: "/changes",
        label: "变更签证",
        permission: "change:record:read",
        description: "设计变更、技术评估、审批、现场签证、工程量确认、费用测算与实施跟踪",
      },
      {
        href: "/settlements",
        label: "工程结算",
        permission: PERMISSIONS.SETTLEMENT_VIEW,
        description: "计量申报、现场核实、工程量确认、进度款结算、保证金、发票与支付申请",
      },
      {
        href: "/site-logs",
        label: "现场日志",
        permission: PERMISSIONS.SITE_LOG_VIEW,
        description: "施工日志、日报与统计分析",
      },
      {
        href: "/testing",
        label: "试验检测",
        permission: PERMISSIONS.TESTING_VIEW,
        description: "试验计划、检测项目与标准、取样送检、检测报告、结果判定、不合格处理、复检闭环与统计分析",
      },
      {
        href: "/reports",
        label: "统计报表",
        permission: PERMISSIONS.SETTLEMENT_VIEW,
        description: "项目综合报表与经营驾驶舱：进度、成本、质量、安全、设备、劳务、变更、结算等 14 个业务分区",
      },
    ],
  },
  {
    id: "labor",
    label: "劳务与人员管理",
    items: [
      {
        href: "/labor",
        label: "劳务工作台",
        permission: PERMISSIONS.LABOR_VIEW,
        description: "劳务公司、班组、人员档案、进退场、证书、考勤、培训交底与工资台账",
      },
    ],
  },
];

export const NAV_ITEMS: readonly NavItem[] = NAV_SECTIONS.flatMap((section) => section.items);

export const BREADCRUMB_HOME: NavItem = { href: "/dashboard", label: "工作台" };

export function findNavItem(pathname: string): NavItem | undefined {
  return NAV_ITEMS.find((item) => pathname === item.href || pathname.startsWith(`${item.href}/`));
}

export interface Breadcrumb {
  href?: string;
  label: string;
}

export function buildBreadcrumbs(pathname: string): Breadcrumb[] {
  const crumbs: Breadcrumb[] = [];
  const isDashboard = pathname === BREADCRUMB_HOME.href;

  if (!isDashboard) {
    crumbs.push({ href: BREADCRUMB_HOME.href, label: BREADCRUMB_HOME.label });
  }

  if (pathname.startsWith("/organization")) {
    crumbs.push({ label: "组织管理" });
  }

  const item = findNavItem(pathname);
  if (item) {
    crumbs.push({ href: item.href, label: item.label });
  } else {
    const last = pathname.split("/").filter(Boolean).pop();
    crumbs.push({ label: last ?? BREADCRUMB_HOME.label });
  }

  return crumbs;
}
