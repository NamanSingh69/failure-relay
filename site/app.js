(function(){
var tip;function hide(){if(tip){tip.remove();tip=null}}
document.addEventListener('pointerover',function(e){var t=e.target.getAttribute&&e.target.getAttribute('data-t');hide();if(!t)return;
tip=document.createElement('div');tip.id='tip';tip.textContent=t;document.body.appendChild(tip);
var r=e.target.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;
tip.style.left=Math.max(8,Math.min(r.left,document.documentElement.clientWidth-w-8))+'px';tip.style.top=(r.top-h-8>8?r.top-h-8:r.bottom+8)+'px'});
addEventListener('scroll',hide,{passive:true});
document.getElementById('copy').addEventListener('click',function(){var s=document.getElementById('copied'),q=document.getElementById('reminder');
function sel(){var r=document.createRange();r.selectNodeContents(q);var g=getSelection();g.removeAllRanges();g.addRange(r);s.textContent='Selected. Press Ctrl+C or Cmd+C.'}
if(navigator.clipboard)navigator.clipboard.writeText(q.textContent).then(function(){s.textContent='Copied.'},sel);else sel()});
})();
