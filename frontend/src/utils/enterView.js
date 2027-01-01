// Shared by workspace navigation and analytics tabs. Filters refresh in place.
export function enterView(target) {
  if (!target?.animate || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  target.animate([
    { opacity: .6, transform: 'translateY(6px)' },
    { opacity: 1, transform: 'translateY(0)' },
  ], { duration: 210, easing: 'cubic-bezier(.16, 1, .3, 1)' });
}
