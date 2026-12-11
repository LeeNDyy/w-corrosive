export const HORIZONS = [
  { days: 90, label: '3 месяца' },
  { days: 180, label: '6 месяцев' },
  { days: 365, label: '12 месяцев' },
];

export const CRITICAL_THINNING_RATIO = 0.12;
export const CRITICAL_THINNING_PERCENT = 12;

export const criticalWallLimit = current => (current != null ? current * (1 - CRITICAL_THINNING_RATIO) : null);

export const formatNumber = (value, digits = 2) => new Intl.NumberFormat('ru-RU', {
  maximumFractionDigits: digits,
}).format(value);

export const corrosionLabel = observed => observed == null ? 'Нет данных' : observed ? 'Да' : 'Нет';

export const wallAt = ({ current, rate }, days) => Math.max(0, current - rate * (days / 365));

export const thinningPercentAt = ({ current, rate }, days) => {
  if (!current || current <= 0) return 0;
  return ((current - wallAt({ current, rate }, days)) / current) * 100;
};

export const wallRangeAt = ({ current, referenceRates }, days) => [
  wallAt({ current, rate: Math.max(...referenceRates) }, days),
  wallAt({ current, rate: Math.min(...referenceRates) }, days),
];
