export function trackPolicyIndex() {
  const links = [...document.querySelectorAll('.policy-index a')];
  const topics = links.map(link => document.querySelector(link.hash));
  function updateIndex() {
    const atEnd = scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
    const active = atEnd ? topics.length - 1 : topics.reduce((current, topic, index) =>
      topic.getBoundingClientRect().top <= innerHeight * .25 ? index : current, 0);
    if (links[active].hasAttribute('aria-current')) return;
    for (const link of links) link.removeAttribute('aria-current');
    links[active].setAttribute('aria-current', 'location');
  }
  const controller = new AbortController();
  const { signal } = controller;
  window.addEventListener('scroll', updateIndex, { passive: true, signal });
  window.addEventListener('resize', updateIndex, { signal });
  window.addEventListener('vasha-language', updateIndex, { signal });
  window.addEventListener('load', updateIndex, { signal });
  updateIndex();
  return () => controller.abort();
}
