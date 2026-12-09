"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries/en";
import { SEARCH_PAGE_SIZE, searchDoctors } from "@/lib/api/doctors";
import type { Doctor, DoctorSearch as DoctorFilters, SpecialtyCode } from "@/lib/api/types";
import { fill, formatDate, formatPrice, formatRating, formatTime, initials } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { EmptyState } from "../common/empty-state";
import { Notice } from "../common/notice";
import { PersonAvatar } from "../common/person-avatar";
import { Stars } from "../common/stars";
import { ClockIcon, MapPinIcon, SearchIcon } from "../icons";

type Text = Pick<Dictionary, "specialties" | "common"> & { search: Dictionary["patient"]["search"] };

const PRICES = [30, 40, 50, 60];
const RATINGS = [4, 4.5];

/**
 * Sends the filters to doctor-availability-service (GET /doctors, public), 300 ms after the last
 * change, and pages through the results with "Show more". The first page comes from the server.
 */
export function DoctorSearch({ doctors, cities, locale, t }: { doctors: Doctor[]; cities: string[]; locale: Locale; t: Text }) {
  const [query, setQuery] = useState("");
  const [specialty, setSpecialty] = useState("");
  const [city, setCity] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [minRating, setMinRating] = useState("");
  const [results, setResults] = useState(doctors);
  const [hasMore, setHasMore] = useState(doctors.length === SEARCH_PAGE_SIZE);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const first = useRef(true);
  const s = t.search;

  const filters = useMemo<DoctorFilters>(() => ({
    query: query.trim() || undefined,
    specialty: (specialty || undefined) as SpecialtyCode | undefined,
    city: city || undefined,
    maxPrice: maxPrice ? Number(maxPrice) : undefined,
    minRating: minRating ? Number(minRating) : undefined,
  }), [query, specialty, city, maxPrice, minRating]);

  useEffect(() => {
    if (first.current) { first.current = false; return; } // first page already rendered by the server
    let stale = false;
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const page = await searchDoctors({ ...filters, limit: SEARCH_PAGE_SIZE, offset: 0 });
        if (stale) return;
        setResults(page);
        setHasMore(page.length === SEARCH_PAGE_SIZE);
        setFailed(false);
      } catch {
        if (!stale) setFailed(true);
      } finally {
        if (!stale) setLoading(false);
      }
    }, 300);
    return () => { stale = true; clearTimeout(timer); };
  }, [filters]);

  async function more() {
    setLoading(true);
    try {
      const page = await searchDoctors({ ...filters, limit: SEARCH_PAGE_SIZE, offset: results.length });
      setResults((prev) => [...prev, ...page.filter((d) => !prev.some((p) => p.id === d.id))]);
      setHasMore(page.length === SEARCH_PAGE_SIZE);
      setFailed(false);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }

  const reset = () => { setQuery(""); setSpecialty(""); setCity(""); setMaxPrice(""); setMinRating(""); };

  const select = "w-full";
  return (
    <div className="space-y-4">
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-6">
        <div className="relative sm:col-span-2">
          <SearchIcon className="pointer-events-none absolute start-2.5 top-1/2 size-3.5 -translate-y-1/2 text-fg-3" />
          <Input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={s.placeholder} aria-label={s.placeholder} className="ps-8" />
        </div>
        <NativeSelect wrapperClassName={select} value={specialty} onChange={(e) => setSpecialty(e.target.value)} aria-label={s.specialty}>
          <NativeSelectOption value="">{s.specialty}: {t.common.any}</NativeSelectOption>
          {(Object.keys(t.specialties) as SpecialtyCode[]).map((code) => <NativeSelectOption key={code} value={code}>{t.specialties[code]}</NativeSelectOption>)}
        </NativeSelect>
        <NativeSelect wrapperClassName={select} value={city} onChange={(e) => setCity(e.target.value)} aria-label={s.city}>
          <NativeSelectOption value="">{s.city}: {t.common.any}</NativeSelectOption>
          {cities.map((c) => <NativeSelectOption key={c} value={c}>{c}</NativeSelectOption>)}
        </NativeSelect>
        <NativeSelect wrapperClassName={select} value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} aria-label={s.maxPrice}>
          <NativeSelectOption value="">{s.maxPrice}: {t.common.any}</NativeSelectOption>
          {PRICES.map((p) => <NativeSelectOption key={p} value={p}>≤ {formatPrice(locale, p)}</NativeSelectOption>)}
        </NativeSelect>
        <NativeSelect wrapperClassName={select} value={minRating} onChange={(e) => setMinRating(e.target.value)} aria-label={s.minRating}>
          <NativeSelectOption value="">{s.minRating}: {t.common.any}</NativeSelectOption>
          {RATINGS.map((r) => <NativeSelectOption key={r} value={r}>{fill(s.ratingAtLeast, { n: formatRating(locale, r) })}</NativeSelectOption>)}
        </NativeSelect>
      </div>

      <p className="text-ui text-fg-3" aria-live="polite">
        {loading ? t.common.loading : fill(hasMore ? s.resultsMore : s.results, { n: results.length })}
      </p>
      {failed && <Notice tone="destructive">{t.common.errors.generic}</Notice>}

      {results.length === 0 ? (
        <Card><EmptyState icon={<SearchIcon />} title={s.noResults} action={<Button variant="outline" size="sm" onClick={reset}>{s.reset}</Button>} /></Card>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {results.map((d) => {
            const href = `/${locale}/patient/doctors/${d.id}`;
            const name = `Dr. ${d.firstName} ${d.lastName}`;
            return (
              <li key={d.id}>
                <Card className="h-full gap-3 p-3.5 transition-[border-color,box-shadow,transform] duration-200 hover:-translate-y-0.5 hover:border-border-strong hover:shadow-[0_4px_12px_-6px_rgba(0,0,0,0.1)] motion-reduce:hover:translate-y-0">
                  <div className="flex items-start gap-3">
                    <PersonAvatar initials={initials(name)} size="lg" />
                    <div className="min-w-0 flex-1">
                      <Link href={href} className="font-medium hover:text-primary">{name}</Link>
                      <p className="text-ui text-primary">{t.specialties[d.specialty]}</p>
                      <p className="mt-1 flex items-center gap-1.5 text-ui text-fg-2">
                        <Stars value={d.rating} />
                        <span className="font-medium tabular-nums">{formatRating(locale, d.rating)}</span>
                        <span className="text-fg-4">({fill(t.common.reviews, { n: d.ratingCount })})</span>
                      </p>
                    </div>
                    <div className="text-end">
                      <p className="text-base font-semibold tabular-nums">{formatPrice(locale, d.price)}</p>
                      <p className="text-xs text-fg-3">{t.common.perVisit}</p>
                    </div>
                  </div>
                  <div className="space-y-1 text-ui text-fg-2">
                    <p className="flex items-center gap-2"><MapPinIcon className="size-3.5 text-fg-4" />{d.facilityName} · {d.city}</p>
                    <p className="flex items-center gap-2">
                      <ClockIcon className="size-3.5 text-fg-4" />
                      {d.nextAvailable ? (
                        <>{s.nextAvailable}: <span className="font-medium text-foreground">{formatDate(locale, d.nextAvailable)} · <span dir="ltr" className="tabular-nums">{formatTime(d.nextAvailable)}</span></span></>
                      ) : s.noAvailability}
                    </p>
                  </div>
                  <div className="mt-auto flex border-t border-divider pt-3">
                    <Button asChild size="sm"><Link href={href}>{s.book}</Link></Button>
                  </div>
                </Card>
              </li>
            );
          })}
        </ul>
      )}
      {hasMore && results.length > 0 && (
        <div className="flex justify-center">
          <Button variant="outline" onClick={more} disabled={loading}>{loading ? t.common.loading : s.more}</Button>
        </div>
      )}
    </div>
  );
}
