export const HORIZONS = [
  { days: 90, label: '3 месяца' },
  { days: 180, label: '6 месяцев' },
  { days: 365, label: '12 месяцев' },
];

export const formatNumber = (value, digits = 2) => new Intl.NumberFormat('ru-RU', {
  maximumFractionDigits: digits,
}).format(value);

export const corrosionLabel = observed => observed == null ? 'Нет данных' : observed ? 'Да' : 'Нет';

export const wallAt = ({ current, rate }, days) => Math.max(0, current - rate * (days / 365));

export const wallRangeAt = ({ current, referenceRates }, days) => [
  wallAt({ current, rate: Math.max(...referenceRates) }, days),
  wallAt({ current, rate: Math.min(...referenceRates) }, days),
];
