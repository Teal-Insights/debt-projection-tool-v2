import { readFileSync } from 'node:fs';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import App from '../src/App';
import { CountrySelector } from '../src/components/CountrySelector';
import { Footer } from '../src/components/Footer';
import { MethodologyPage } from '../src/components/MethodologyPage';
import countriesData from '../src/data/countries.json';
import acceptedAprilData from '../data/weo/2026-04/countries.json';
import type { CountryState } from '../src/types';
import { recompute } from '../src/engine';
import { getInputScenarioState } from '../src/inputProvenance';
import {
  SELECTABLE_COUNTRIES, WEO_METADATA, WEO_VINTAGE_DATE, FX_SHARE_COVERAGE,
  HISTORICAL_YEARS, PROJECTION_YEARS, HORIZON_YEARS,
  buildInitialSliders, getCountry, isSelectableCountry, loadCountries,
  type RawCountry,
} from '../src/countryData';

const rawCountries = countriesData.countries as unknown as RawCountry[];
const rawCountry = (iso = 'usa') =>
  structuredClone(rawCountries.find(country => country.iso === iso)!);

// Independently read from the frozen October workbook, not calculated from
// the app dataset. Source SHA: 2aa4f70a05931197b41ed7e0202dc56eee8d816858ac14521e4f8f5dbc38696c.
const auditedOctoberRoster = 'ABW AGO AND ARE ARG ARM ATG AUS AUT AZE BDI BEL BEN BFA BGD BGR BHR BHS BIH BLR BLZ BOL BRA BRB BTN BWA CAF CAN CHE CHL CHN CIV CMR COD COG COL COM CPV CRI CYP CZE DEU DJI DMA DNK DOM DZA EGY ESP EST ETH FIN FJI FRA FSM GAB GBR GEO GHA GIN GMB GNB GNQ GRC GRD GTM GUY HND HRV HTI HUN IDN IND IRL IRN IRQ ISL ISR ITA JAM JOR JPN KAZ KEN KGZ KHM KNA KOR KOS LAO LBR LCA LKA LSO LTU LUX LVA MAR MDA MDG MDV MEX MHL MKD MLI MLT MMR MNE MNG MOZ MRT MUS MWI MYS NAM NER NGA NIC NLD NOR NPL NZL OMN PAK PAN PER PHL PNG POL PRI PRT PRY QAT ROU RUS RWA SAU SLB SLE SLV SMR SRB STP SUR SVK SVN SWE SWZ SYC TCD TGO THA TJK TON TTO TUN TUR TZA UGA UKR URY USA UZB VCT VNM VUT ZAF ZMB ZWE'.toLowerCase().split(' ');

describe('production WEO loader and selector membership', () => {
  it('retains exactly the independently audited October six-year roster', () => {
    expect(SELECTABLE_COUNTRIES.map(country => country.iso).sort()).toEqual(auditedOctoberRoster);
    expect(WEO_METADATA.selectable_country_count).toBe(169);
    expect(WEO_METADATA.country_count).toBe(191);
    expect(WEO_METADATA.source_country_count).toBe(197);
    expect(WEO_METADATA.source_sha256).toBe(
      '2aa4f70a05931197b41ed7e0202dc56eee8d816858ac14521e4f8f5dbc38696c',
    );
    expect(SELECTABLE_COUNTRIES.some(country => ['alb', 'sen', 'nru', 'ven'].includes(country.iso))).toBe(false);
    expect(getCountry('kos').iso).toBe('kos');
    expect(getCountry('srb').iso).toBe('srb');
  });

  it('preserves alphabetical selector order without reordering frozen source rows', () => {
    const names = SELECTABLE_COUNTRIES.map(country => country.name);
    expect(names).toEqual([...names].sort((left, right) => left.localeCompare(right, 'en')));
    expect(rawCountries.map(country => country.iso))
      .toEqual(rawCountries.map(country => country.iso).sort());
    expect(SELECTABLE_COUNTRIES[0].iso).toBe('dza');
    expect(SELECTABLE_COUNTRIES[0].fxShareDefault?.kind).toBe('observed');
    const app = renderToStaticMarkup(<App />);
    expect(app).toContain('Algeria');
    expect(app).toContain('Sourced DSA default');
    expect(app).not.toContain('FX-share coverage unavailable');
  });

  it.each(SELECTABLE_COUNTRIES)('selects and resets $iso through the production path', country => {
    expect(getCountry(country.iso)).toBe(country);
    expect(country.historical.map(point => point.year)).toEqual(HISTORICAL_YEARS);
    expect(country.baselineProjection!.map(point => point.year)).toEqual(PROJECTION_YEARS);
    expect(country.historical[3].debtPct).toBe(country.startingDebtPct);
    const reset = buildInitialSliders(country);
    for (const key of Object.keys(reset) as Array<keyof typeof reset>) {
      expect(reset[key]).toHaveLength(HORIZON_YEARS);
      expect(reset[key].every(Number.isFinite)).toBe(true);
      expect(country.defaults[key]).toBe(reset[key][0]);
      expect(reset[key]).not.toBe(country.yearlyDefaults![key]);
    }
    expect(country.fxShareDefault).toBeDefined();
    expect(reset.fcuShare.every(value => value === country.fxShareDefault!.modelValuePct)).toBe(true);
    expect(country.historicalFcuShare).toBe(country.fxShareDefault!.modelValuePct);

    // This is the actual engine and production FX transform, not an algebraic test double.
    const result = recompute({ country, sliders: reset, horizonYears: HORIZON_YEARS });
    expect(result.path).toHaveLength(HISTORICAL_YEARS.length + HORIZON_YEARS);
    for (const [index, baseline] of country.baselineProjection!.entries()) {
      const actual = result.path.find(point => point.year === baseline.year)!;
      expect(Number.isFinite(actual.debtPct)).toBe(true);
      expect(Math.abs(actual.debtPct - baseline.debtPct)).toBeLessThan(1e-9);
      const channels = result.decomposition[index];
      const previousDebt = index === 0 ? country.startingDebtPct : result.decomposition[index - 1].debtPct;
      expect(Object.values(channels).every(Number.isFinite)).toBe(true);
      expect(Math.abs(channels.deltaRG + channels.deltaFx + channels.deltaPb + channels.deltaOther -
        (channels.debtPct - previousDebt))).toBeLessThan(1e-9);
    }

    reset.realGdpGrowth[0] += 1;
    expect(getInputScenarioState(reset.realGdpGrowth, country.yearlyDefaults!.realGdpGrowth).kind)
      .toBe('user_defined');
    const edited = recompute({ country, sliders: reset, horizonYears: HORIZON_YEARS });
    expect(edited.path.find(point => point.year === 2026)!.debtPct)
      .not.toBe(result.path.find(point => point.year === 2026)!.debtPct);
    const restored = buildInitialSliders(getCountry(country.iso));
    expect(restored).toEqual(country.yearlyDefaults);
    expect(recompute({ country, sliders: restored, horizonYears: HORIZON_YEARS }).path)
      .toEqual(result.path);

    const selector = renderToStaticMarkup(
      <CountrySelector countries={SELECTABLE_COUNTRIES} value={country.iso} onChange={() => undefined} />,
    );
    // The actual selector receives exactly the production roster and resolves every member.
    expect(selector).not.toContain('Select a country');
    expect(selector).toContain('country-selector__trigger-text');
  });

  it('falls back to the first eligible economy for removed or unknown selections', () => {
    expect(getCountry('ven')).toBe(SELECTABLE_COUNTRIES[0]);
    expect(getCountry('unknown')).toBe(SELECTABLE_COUNTRIES[0]);
  });

  it.each([null, Number.NaN, Number.POSITIVE_INFINITY])('rejects missing or nonfinite required values (%s)', value => {
    const country = rawCountry();
    country.yearlyDefaults!.realGdpGrowth[3] = value;
    expect(isSelectableCountry(country)).toBe(false);
    expect(loadCountries([country])).toEqual([]);
  });

  it('keeps a genuine numeric zero and the inclusive rate guard boundaries', () => {
    const country = rawCountry();
    country.defaults.primaryBalance = 0;
    country.yearlyDefaults!.primaryBalance[0] = 0;
    country.defaults.realInterestRate = -20;
    country.yearlyDefaults!.realInterestRate[0] = -20;
    country.yearlyDefaults!.realInterestRate[5] = 50;
    expect(isSelectableCountry(country)).toBe(true);
    country.yearlyDefaults!.realInterestRate[5] = 50.00000001;
    expect(isSelectableCountry(country)).toBe(false);
  });

  it('rejects zero prior debt and invalid growth denominators without inventing rates', () => {
    const zeroAnchor = rawCountry();
    zeroAnchor.startingDebtPct = 0;
    zeroAnchor.historical[3].debtPct = 0;
    expect(isSelectableCountry(zeroAnchor)).toBe(false);
    const zeroPrior = rawCountry();
    zeroPrior.baselineProjection![4].debtPct = 0;
    expect(isSelectableCountry(zeroPrior)).toBe(false);
    const growth = rawCountry();
    growth.defaults.realGdpGrowth = -100;
    growth.yearlyDefaults!.realGdpGrowth[0] = -100;
    expect(isSelectableCountry(growth)).toBe(false);
  });

  it('rejects a negative gross-debt endpoint that the engine would floor, and allows a terminal zero', () => {
    const country = rawCountry();
    country.startingDebtPct = 100;
    country.historical = HISTORICAL_YEARS.map(year => ({ year, debtPct: 100 }));
    country.baselineProjection = PROJECTION_YEARS.map(year => ({ year, debtPct: 100 }));
    country.baselineProjection[5].debtPct = -1;
    country.defaults.realGdpGrowth = 0;
    country.defaults.primaryBalance = 0;
    country.defaults.realInterestRate = 0;
    country.yearlyDefaults!.realGdpGrowth = [0, 0, 0, 0, 0, 0];
    country.yearlyDefaults!.realInterestRate = [0, 0, 0, 0, 0, 0];
    country.yearlyDefaults!.primaryBalance = [0, 0, 0, 0, 0, 101];
    expect(isSelectableCountry(country)).toBe(false);
    expect(loadCountries([country])).toEqual([]);

    country.baselineProjection[5].debtPct = 0;
    country.yearlyDefaults!.primaryBalance[5] = 100;
    expect(isSelectableCountry(country)).toBe(true);
    const terminalZero = loadCountries([country])[0];
    const result = recompute({ country: terminalZero, sliders: buildInitialSliders(terminalZero) });
    expect(result.endOfHorizon.debtPct).toBe(0);

    country.historical[0].debtPct = -1;
    expect(isSelectableCountry(country)).toBe(false);
  });

  it('rejects malformed windows, scalar drift, nonfinite anchors and duplicate codes', () => {
    const wrongYear = rawCountry();
    wrongYear.baselineProjection![2].year = 2029;
    expect(isSelectableCountry(wrongYear)).toBe(false);
    const shortArray = rawCountry();
    shortArray.yearlyDefaults!.realInterestRate.pop();
    expect(isSelectableCountry(shortArray)).toBe(false);
    const wrongScalar = rawCountry();
    wrongScalar.defaults.realInterestRate! += 0.01;
    expect(isSelectableCountry(wrongScalar)).toBe(false);
    const anchor = rawCountry();
    anchor.startingDebtPct = Number.NaN;
    expect(isSelectableCountry(anchor)).toBe(false);
    const missingHistory = rawCountry();
    missingHistory.historical[1].debtPct = Number.POSITIVE_INFINITY;
    expect(isSelectableCountry(missingHistory)).toBe(false);
    expect(() => loadCountries([rawCountry(), rawCountry()])).toThrow('duplicate');
  });
});

describe('retained April precision regression', () => {
  it('preserves the archived Japan failure and restores Reset using the same source values', () => {
    const archived = structuredClone(
      acceptedAprilData.countries.find(country => country.iso === 'jpn'),
    ) as unknown as CountryState;
    const oldResult = recompute({ country: archived, sliders: buildInitialSliders(archived) });
    const old2029 = oldResult.path.find(point => point.year === 2029)!.debtPct;
    const published2029 = archived.baselineProjection!.find(point => point.year === 2029)!.debtPct;
    expect(Math.abs(old2029 - published2029)).toBeCloseTo(0.0017139350712227497, 12);
    const repaired = structuredClone(archived);
    const originalRates = [...archived.yearlyDefaults!.realInterestRate];
    for (let index = 0; index < HORIZON_YEARS; index += 1) {
      const previous = index === 0 ? archived.startingDebtPct : archived.baselineProjection![index - 1].debtPct;
      const debt = archived.baselineProjection![index].debtPct;
      const growth = archived.yearlyDefaults!.realGdpGrowth[index];
      const balance = archived.yearlyDefaults!.primaryBalance[index];
      repaired.yearlyDefaults!.realInterestRate[index] =
        (((debt + balance) * (1 + growth / 100) / previous) - 1) * 100;
    }
    repaired.defaults.realInterestRate = repaired.yearlyDefaults!.realInterestRate[0];
    expect(isSelectableCountry(archived as RawCountry)).toBe(true);
    expect(isSelectableCountry(repaired as RawCountry)).toBe(true);
    expect(repaired.historical).toEqual(archived.historical);
    expect(repaired.baselineProjection).toEqual(archived.baselineProjection);
    expect(repaired.yearlyDefaults!.realGdpGrowth).toEqual(archived.yearlyDefaults!.realGdpGrowth);
    expect(repaired.yearlyDefaults!.primaryBalance).toEqual(archived.yearlyDefaults!.primaryBalance);
    for (const [index, rate] of repaired.yearlyDefaults!.realInterestRate.entries()) {
      expect(Math.abs(rate - originalRates[index])).toBeLessThanOrEqual(0.0005);
    }
    const corrected = recompute({ country: repaired, sliders: buildInitialSliders(repaired) });
    for (const baseline of repaired.baselineProjection!) {
      expect(Math.abs(corrected.path.find(point => point.year === baseline.year)!.debtPct - baseline.debtPct))
        .toBeLessThan(1e-9);
    }
  });
});

describe('independent October workbook anchors and current display', () => {
  it.each([
    ['usa', 124.377, 2.328, -4.924, 126.79],
    ['gbr', 102.056, 1.27, -1.148, 101.975],
    ['bra', 93.329, 2.182, -0.339, 97.01],
  ] as const)('matches independently audited %s published cells without changing the balance sign',
    (iso, debt2025, growth2026, primary2026, debt2026) => {
      const country = getCountry(iso);
      expect(country.startingDebtPct).toBe(debt2025);
      expect(country.defaults.realGdpGrowth).toBe(growth2026);
      expect(country.defaults.primaryBalance).toBe(primary2026);
      expect(country.baselineProjection![0].debtPct).toBe(debt2026);
      expect(country.defaults.realInterestRate)
        .toBeCloseTo((((debt2026 + primary2026) * (1 + growth2026 / 100) / debt2025) - 1) * 100, 12);
    });

  it('couples the rendered vintage, exact workbook, retrieval date and coverage to the active data', () => {
    const app = renderToStaticMarkup(<App />);
    const footer = renderToStaticMarkup(<Footer />);
    const methodology = renderToStaticMarkup(<MethodologyPage onReturnToTool={() => undefined} />);
    expect(WEO_METADATA.source_vintage).toBe('IMF WEO October 2026');
    expect(app).toContain(WEO_METADATA.source_vintage);
    expect(app).toContain(`${SELECTABLE_COUNTRIES.length} economies with complete 2026–2031 inputs`);
    expect(footer).toContain(WEO_METADATA.source_vintage);
    expect(methodology).toContain(`exact ${WEO_VINTAGE_DATE} workbook`);
    expect(methodology).toContain(WEO_METADATA.extracted_from);
    expect(methodology).toContain(WEO_METADATA.extracted_date);
    expect(methodology).toContain('latest IMF DataMapper');
    expect(methodology).toContain('by construction');
    expect(methodology).toContain(String(FX_SHARE_COVERAGE.observed));
    expect(methodology).toContain(String(FX_SHARE_COVERAGE.missing));
    const htmlMeta = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
    const socialCard = readFileSync(new URL('../public/og-card.svg', import.meta.url), 'utf8');
    for (const copy of [htmlMeta, socialCard]) {
      expect(copy).toContain(WEO_METADATA.source_vintage);
      expect(copy).toContain(`${SELECTABLE_COUNTRIES.length} economies`);
      expect(copy).not.toContain('April 2026');
    }
    expect(app + footer + methodology).not.toContain('April 2026');
  });
});
