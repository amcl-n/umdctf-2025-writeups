% curl -s http://136.71.2.216:6011/static/js/preview.js
(function(){
  var el = document.getElementById('preview'), raw = document.getElementById('form-data');
  if (!el || !raw) return;
  var FRAMING = 'iframe,frame,object,embed,frameset,portal';
  function sweep(root){
    var n = root.querySelectorAll(FRAMING);
    for (var i = 0; i < n.length; i++) n[i].remove();
    var all = root.querySelectorAll('*');
    for (var j = 0; j < all.length; j++) if (all[j].shadowRoot) sweep(all[j].shadowRoot);
  }
  var tpl = document.createElement('template');
  tpl.innerHTML = JSON.parse(raw.textContent);
  var strip = tpl.content.querySelectorAll('svg > script');
  for (var k = 0; k < strip.length; k++) strip[k].remove();
  el.innerHTML = tpl.innerHTML;
  sweep(el);
  try { new MutationObserver(function(){ sweep(el); }).observe(el, { childList: true, subtree: true }); } catch (_) {}
})();