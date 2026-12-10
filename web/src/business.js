export const businessDefaults = Object.freeze({
  oilRate: 20,
  margin: 15000,
  failureRisk: 22.5,
  plannedPrice: 1000000,
  plannedDays: 1,
  emergencyPrice: 1200000,
  emergencyDays: 6,
  diagnosticPrice: 40000,
  diagnosticDays: 0,
  sensitivity: 80,
  specificity: 90,
  effectiveness: 80,
});

export const percentageFields = new Set(['failureRisk', 'sensitivity', 'specificity', 'effectiveness']);

export function readBusinessInputs(fields) {
  const values = {};
  for (const [name, raw] of Object.entries(fields)) {
    const text = String(raw).trim().replace(/\s/g, '').replace(',', '.');
    const value = Number(text);
    if (!/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(text) || !Number.isFinite(value) ||
      (percentageFields.has(name) && value > 100)) return null;
    values[name] = value;
  }
  return values;
}

export function estimateOilRate({ liquidRate, waterCut }, rawDensity) {
  const density = readBusinessInputs({ density: rawDensity })?.density;
  if (!Number.isFinite(liquidRate) || liquidRate < 0 ||
      !Number.isFinite(waterCut) || waterCut < 0 || waterCut > 100 || !(density > 0)) return null;
  const estimate = liquidRate * ((100 - waterCut) / 100) * density;
  return Number.isFinite(estimate) ? estimate : null;
}

function afterDiagnosis(failures, otherWells, failureLoss, plannedCost, effectiveness) {
  const probability = failures + otherWells;
  if (!probability) return { cost: 0, risk: null, action: null };
  const wait = failures * failureLoss;
  // Both costs are weighted by the probability of receiving this result.
  const replace = probability * plannedCost + wait * (1 - effectiveness);
  return {
    cost: Math.min(wait, replace),
    risk: failures / probability,
    action: replace < wait ? 'replace' : 'wait',
  };
}

export function calculateBusinessEffect(inputs) {
  const {
    oilRate, margin, failureRisk, plannedPrice, plannedDays, emergencyPrice, emergencyDays,
    diagnosticPrice, diagnosticDays, sensitivity, specificity, effectiveness: percentEffectiveness,
  } = inputs;
  const risk = failureRisk / 100;
  const truePositive = sensitivity / 100;
  const trueNegative = specificity / 100;
  const effectiveness = percentEffectiveness / 100;
  const dailyMargin = oilRate * margin;
  const failureLoss = emergencyPrice + emergencyDays * dailyMargin;
  const plannedCost = plannedPrice + plannedDays * dailyMargin;
  const diagnosticCost = diagnosticPrice + diagnosticDays * dailyMargin;
  const wait = risk * failureLoss;
  const replace = plannedCost + wait * (1 - effectiveness);
  const positive = afterDiagnosis(risk * truePositive, (1 - risk) * (1 - trueNegative),
    failureLoss, plannedCost, effectiveness);
  const negative = afterDiagnosis(risk * (1 - truePositive), (1 - risk) * trueNegative,
    failureLoss, plannedCost, effectiveness);
  const diagnose = diagnosticCost + positive.cost + negative.cost;
  const costs = { wait, diagnose, replace };
  if (![dailyMargin, failureLoss, plannedCost, diagnosticCost, ...Object.values(costs)].every(Number.isFinite)) return null;
  const best = Object.keys(costs).reduce((a, b) => costs[b] < costs[a] ? b : a);
  const preventableLoss = effectiveness * failureLoss;
  return {
    costs, best, positive, negative, dailyMargin, failureLoss, plannedCost,
    saving: wait - costs[best],
    threshold: preventableLoss > 0 ? plannedCost / preventableLoss : null,
  };
}
