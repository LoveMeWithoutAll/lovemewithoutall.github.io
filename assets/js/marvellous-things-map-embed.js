(() => {
  const frame = document.getElementById('marvellous-things-map');
  if (!frame) return;

  let observer;

  function observeMapHeight() {
    observer?.disconnect();
    const body = frame.contentDocument?.body;
    if (!body?.classList.contains('embedded')) return;

    const resizeFrame = () => {
      frame.height = String(Math.ceil(body.getBoundingClientRect().height));
    };

    resizeFrame();
    observer = new ResizeObserver(resizeFrame);
    observer.observe(body);
  }

  frame.addEventListener('load', observeMapHeight);
  observeMapHeight();
})();
