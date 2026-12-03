"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import type { Doctor, SpecialtyCode } from "@/lib/api/types";
import { fill, formatDate, formatPrice, formatRating, formatTime, initials } from "@/lib/format";
import { Avatar, Button, ButtonLink, Card, EmptyState, Input, Select, Stars } from "../ui";
import { ClockIcon, MapPinIcon, SearchIcon } from "../icons";

type Text = Pick<Dictionary, "specialties" | "common"> & { search: Dictionary["patient"]["search"] };

const PRICES = [30, 40, 50, 60];
const RATINGS = [4, 4.5];

/**
 * Filters the list on the client for now.
 * TODO(api): send the filters to searchDoctors() (query string), with pagination, once the
 * catalogue is large; the gateway can cache these reads (report: browsing load >> booking load).
 */
export function DoctorSearch({ doctors, cities, locale, t }: { doctors: Doctor[]; cities: string[]; locale: Locale; t: Text }) {
  const [query, setQuery] = useState("");
  const [specialty, setSpecialty] = useState("");
  const [city, setCity] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [minRating, setMinRating] = useState("");
  const s = t.search;

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    return doctors.filter(
      (d) =>
        (!q || `${d.firstName} ${d.lastName} ${d.facilityName} ${t.specialties[d.specialty]}`.toLowerCase().includes(q)) &&
        (!specialty || d.specialty === specialty) &&
        (!city || d.city === city) &&
        (!maxPrice || d.price <= Number(maxPrice)) &&
        (!minRating || d.rating >= Number(minRating)),
    );
  }, [doctors, query, specialty, city, maxPrice, minRating, t.specialties]);

  const reset = () => { setQuery(""); setSpecialty(""); setCity(""); setMaxPrice(""); setMinRating(""); };

  return (
    <div className="space-y-6">
      <Card className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-6">
        <div className="relative sm:col-span-2">
          <SearchIcon className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
          <Input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={s.placeholder} aria-label={s.placeholder} className="ps-9" />
        </div>
        <Select value={specialty} onChange={(e) => setSpecialty(e.target.value)} aria-label={s.specialty}>
          <option value="">{s.specialty}: {t.common.any}</option>
          {(Object.keys(t.specialties) as SpecialtyCode[]).map((code) => <option key={code} value={code}>{t.specialties[code]}</option>)}
        </Select>
        <Select value={city} onChange={(e) => setCity(e.target.value)} aria-label={s.city}>
          <option value="">{s.city}: {t.common.any}</option>
          {cities.map((c) => <option key={c} value={c}>{c}</option>)}
        </Select>
        <Select value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} aria-label={s.maxPrice}>
          <option value="">{s.maxPrice}: {t.common.any}</option>
          {PRICES.map((p) => <option key={p} value={p}>≤ {formatPrice(locale, p)}</option>)}
        </Select>
        <Select value={minRating} onChange={(e) => setMinRating(e.target.value)} aria-label={s.minRating}>
          <option value="">{s.minRating}: {t.common.any}</option>
          {RATINGS.map((r) => <option key={r} value={r}>{fill(s.ratingAtLeast, { n: formatRating(locale, r) })}</option>)}
        </Select>
      </Card>

      <p className="text-sm font-medium text-slate-600" aria-live="polite">{fill(s.results, { n: results.length })}</p>

      {results.length === 0 ? (
        <Card><EmptyState icon={<SearchIcon className="size-6" />} title={s.noResults} action={<Button variant="secondary" size="sm" onClick={reset}>{s.reset}</Button>} /></Card>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2">
          {results.map((d) => {
            const href = `/${locale}/patient/doctors/${d.id}`;
            const name = `Dr. ${d.firstName} ${d.lastName}`;
            return (
              <li key={d.id}>
                <Card className="flex h-full flex-col p-5 transition hover:border-teal-300 hover:shadow-md hover:shadow-slate-900/5">
                  <div className="flex items-start gap-4">
                    <Avatar initials={initials(name)} className="size-14 text-lg" />
                    <div className="min-w-0 flex-1">
                      <Link href={href} className="font-semibold text-slate-900 hover:text-teal-700">{name}</Link>
                      <p className="text-sm text-teal-700">{t.specialties[d.specialty]}</p>
                      <p className="mt-1 flex items-center gap-1.5 text-sm text-slate-600">
                        <Stars value={d.rating} />
                        <span className="font-medium tabular-nums">{formatRating(locale, d.rating)}</span>
                        <span className="text-slate-400">({fill(t.common.reviews, { n: d.ratingCount })})</span>
                      </p>
                    </div>
                    <div className="text-end">
                      <p className="text-lg font-bold text-slate-900">{formatPrice(locale, d.price)}</p>
                      <p className="text-xs text-slate-500">{t.common.perVisit}</p>
                    </div>
                  </div>
                  <div className="mt-4 space-y-1.5 text-sm text-slate-600">
                    <p className="flex items-center gap-2"><MapPinIcon className="size-4 text-slate-400" />{d.facilityName} · {d.city}</p>
                    <p className="flex items-center gap-2">
                      <ClockIcon className="size-4 text-slate-400" />
                      {d.nextAvailable ? (
                        <>{s.nextAvailable}: <span className="font-medium text-slate-900">{formatDate(locale, d.nextAvailable)} · <span dir="ltr">{formatTime(d.nextAvailable)}</span></span></>
                      ) : s.noAvailability}
                    </p>
                  </div>
                  <ButtonLink href={href} className="mt-5 self-start" size="sm">{s.book}</ButtonLink>
                </Card>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
