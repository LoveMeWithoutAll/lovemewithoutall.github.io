/* Keep the embedded route map tall enough when its controls or details change. */
(() => {
  const frame = document.getElementById('hanno-map-frame');
  if (!frame) return;

  window.addEventListener('message', (event) => {
    if (event.source !== frame.contentWindow || event.origin !== location.origin) return;
    const data = event.data;
    if (!data || data.type !== 'hanno-map-height' || !Number.isFinite(data.height)) return;
    frame.style.height = Math.min(10000, Math.max(620, Math.ceil(data.height) + 8)) + 'px';
  });
})();
