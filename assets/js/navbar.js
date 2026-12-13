// Opens and closes the mobile menu, the only part of Bootstrap's JavaScript
// the site used. It reuses Bootstrap's CSS classes (collapse, collapsing,
// show, collapsed) so the menu animates as it did with the full bundle.
(function () {
  var toggler = document.querySelector(".navbar-toggler[aria-controls]");
  var menu = toggler && document.getElementById(toggler.getAttribute("aria-controls"));
  if (!menu) return;
  var busy = false;

  function setOpen(open) {
    busy = true;
    toggler.classList.toggle("collapsed", !open);
    toggler.setAttribute("aria-expanded", String(open));

    if (open) {
      menu.classList.remove("collapse");
      menu.classList.add("collapsing");
      void menu.offsetHeight;
      menu.style.height = menu.scrollHeight + "px";
    } else {
      menu.style.height = menu.getBoundingClientRect().height + "px";
      void menu.offsetHeight;
      menu.classList.remove("collapse", "show");
      menu.classList.add("collapsing");
      menu.style.height = "";
    }

    var seconds = parseFloat(getComputedStyle(menu).transitionDuration) || 0;
    setTimeout(function () {
      menu.classList.remove("collapsing");
      menu.classList.add("collapse");
      menu.classList.toggle("show", open);
      menu.style.height = "";
      busy = false;
    }, seconds * 1000 + 20);
  }

  toggler.addEventListener("click", function () {
    if (!busy) setOpen(toggler.getAttribute("aria-expanded") !== "true");
  });
})();
