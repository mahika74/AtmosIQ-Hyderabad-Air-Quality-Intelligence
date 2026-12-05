// Adapted from AirAtlas (MIT): https://github.com/sarvesh-tewari/AirAtlas
export function chartTheme(dark: boolean) {
  return {
    label: dark ? "#a5b5ae" : "#6b7b73",
    axis: dark ? "rgba(255,255,255,0.14)" : "rgba(16,37,31,0.12)",
    split: dark ? "rgba(255,255,255,0.06)" : "rgba(16,37,31,0.06)",
    ink: dark ? "#eff7f1" : "#132b22",
    accent: dark ? "#80d8ae" : "#16865c",
    tooltipBg: dark ? "#1b3028" : "#ffffff",
  };
}
