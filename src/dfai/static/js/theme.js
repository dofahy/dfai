export function initialiseTheme() {
  const themeToggle = document.getElementById("dark-mode-toggle");
  if (!themeToggle) return;

  const savedTheme = localStorage.getItem("darkMode");
  const darkThemeEnabled = savedTheme !== "disabled";
  themeToggle.checked = darkThemeEnabled;
  document.body.classList.toggle("light-mode", !darkThemeEnabled);

  themeToggle.addEventListener("change", () => {
    const enabled = themeToggle.checked;
    document.body.classList.toggle("light-mode", !enabled);
    localStorage.setItem("darkMode", enabled ? "enabled" : "disabled");
  });
}
