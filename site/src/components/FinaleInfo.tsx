import { translate as t, type LocaleProps } from "@/lib/i18n";

import Link from "next/link";
import { contentAuthors } from "@/lib/content-authors";
import { siteIdentity } from "@/lib/site-identity";

const projectLinks = [
  { label: "Documentation", href: "/docs" },
  { label: "Blog", href: "/blog" },
  { label: "Benchmarks", href: "/benchmarks" },
] as const;

const legalLinks = [
  { label: "About", href: "/about" },
  { label: "Terms", href: "/terms" },
  { label: "Privacy", href: "/privacy" },
  { label: "Contact", href: "/contact" },
] as const;

const labelClass =
  "font-mono text-[11px] font-semibold uppercase tracking-[0.2em] text-white";
const navLinkClass =
  "font-mono text-sm font-semibold uppercase leading-7 tracking-[0.12em] transition-opacity hover:opacity-70 md:text-[15px]";

export default function FinaleInfo({ locale = "zh-CN" }: LocaleProps) {
  return (
    <footer
      id="project-info"
      aria-label={t(locale, "项目信息")}
      className="bg-[#168b6d] text-[#f8f8f4]"
    >
      <div className="mx-auto max-w-[1600px] px-5 pb-10 pt-20 md:px-10 md:pb-12 md:pt-24 lg:px-12">
        <div className="grid gap-14 border-t border-white/35 pt-9 lg:grid-cols-2 lg:gap-20">
          <section aria-labelledby="license-heading">
            <h2 id="license-heading" className={labelClass}>
              {t(locale, "License / 开源许可")}</h2>
            <a
              href={siteIdentity.repositoryUrl + "/blob/main/LICENSE"}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-6 inline-flex items-baseline gap-2 font-mono text-xl font-semibold uppercase leading-tight tracking-[0.08em] underline decoration-white/40 underline-offset-8 transition-colors hover:decoration-white md:text-2xl"
            >
              MIT License <span className="text-[0.75em]">↗</span>
            </a>
            <p className="mt-4 font-mono text-xs leading-6 text-white/85">
              {t(locale, "© 2026 Gnosil · 完整许可条款见仓库 LICENSE 文件")}</p>
          </section>

          <section aria-labelledby="operator-heading">
            <h2 id="operator-heading" className={labelClass}>
              {t(locale, "Operator / 运营主体")}</h2>
            <p className="mt-6 font-mono text-xl font-semibold leading-[1.45] tracking-[0.04em] md:text-2xl">
              {locale === "en" ? siteIdentity.operator.englishName : siteIdentity.operator.legalName}
            </p>
            <Link
              href="/about"
              className="mt-4 inline-block font-mono text-xs font-semibold tracking-[0.08em] underline decoration-white/45 underline-offset-4 transition-colors hover:decoration-white"
            >
              {t(locale, "了解项目与运营主体 ↗")}</Link>
          </section>
        </div>

        <div className="mt-16 grid gap-12 border-t border-white/35 pt-8 lg:grid-cols-2 lg:gap-20">
          <nav aria-label={t(locale, "项目链接")}>
            <h2 className={labelClass}>
              {t(locale, "Explore / 项目")}</h2>
            <ul className="mt-6 space-y-3">
              {projectLinks.map((link) => (
                <li key={link.href}>
                  <Link href={link.href} className={navLinkClass}>
                    {link.label}
                  </Link>
                </li>
              ))}
              <li>
                <a href="/uni/" className={navLinkClass}>
                  Uni Desktop
                </a>
              </li>
              <li>
                <a
                  href={siteIdentity.repositoryUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={navLinkClass}
                >
                  GitHub ↗
                </a>
              </li>
            </ul>
          </nav>

          <nav aria-label={t(locale, "网站与法律信息")}>
            <h2 className={labelClass}>
              {t(locale, "Information / 信息")}</h2>
            <ul className="mt-6 space-y-3">
              {legalLinks.map((link) => (
                <li key={link.href}>
                  <Link href={link.href} className={navLinkClass}>
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        </div>

        <div className="mt-16 flex flex-col gap-8 border-t border-white/35 pt-7 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="font-brand-serif whitespace-nowrap text-[clamp(3rem,5vw,5.5rem)] uppercase leading-[0.8] tracking-[-0.075em]">
              SEMANTIX
            </p>
            <p className="mt-5 font-mono text-xs uppercase tracking-[0.15em] text-white/85">
              Open source / MIT License / 2026
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 font-mono text-xs">
            <span className="text-white/85">{t(locale, "维护者")}</span>
            {contentAuthors.map((author) => (
              <Link
                key={author.name}
                href={author.profileUrl}
                className="font-medium underline decoration-transparent underline-offset-4 transition-colors hover:decoration-white"
              >
                {author.name}
              </Link>
            ))}
          </div>
        </div>
      </div>
    </footer>
  );
}
