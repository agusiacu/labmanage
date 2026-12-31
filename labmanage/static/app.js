"use strict";

// Menú desplegable en pantallas chicas.
const botonMenu = document.querySelector(".boton-menu");
if (botonMenu) {
  botonMenu.addEventListener("click", () => {
    const abierto = botonMenu.getAttribute("aria-expanded") === "true";
    botonMenu.setAttribute("aria-expanded", String(!abierto));
  });
}

// Confirmación previa en acciones que no se pueden deshacer con un clic.
document.addEventListener("submit", (evento) => {
  const mensaje = evento.target.dataset.confirmar;
  if (mensaje && !window.confirm(mensaje)) evento.preventDefault();
});
