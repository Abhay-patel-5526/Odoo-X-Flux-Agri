document.addEventListener("DOMContentLoaded", () => {
  const bigha = document.querySelector("[data-bigha]");
  const multiplier = document.querySelector("[data-multiplier]");
  const acres = document.querySelector("[data-acres]");
  if (!bigha || !multiplier || !acres) return;
  const convert = () => {
    const result = Number(bigha.value || 0) * Number(multiplier.value || 0.625);
    acres.value = result ? result.toFixed(3) : "";
  };
  bigha.addEventListener("input", convert);
  multiplier.addEventListener("input", convert);
});
