import Link from "next/link";

const navItems = [
  { href: "/", label: "首页" },
];

export function AppNav() {
  return (
    <header className="border-b">
      <div className="container flex h-14 items-center justify-between">
        <span className="text-sm font-semibold">Construction PM</span>
        <nav className="flex items-center gap-4 text-sm text-muted-foreground">
          {navItems.map((item) => (
            <Link key={item.href} href={item.href} className="hover:text-foreground">
              {item.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
