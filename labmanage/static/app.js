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

// Reposición: copia una misma cantidad en todos los insumos del protocolo.
const botonIgualar = document.querySelector("[data-igualar]");
if (botonIgualar) {
  botonIgualar.addEventListener("click", () => {
    const cantidad = document.getElementById("para_todos").value;
    document.querySelectorAll("[data-cantidad]").forEach((campo) => { campo.value = cantidad; });
  });
}

// Detalle de los gráficos al pasar el mouse o enfocar con el teclado.
const marcas = document.querySelectorAll("[data-detalle]");
if (marcas.length) {
  const globo = document.createElement("div");
  const valor = document.createElement("strong");
  const nombre = document.createElement("span");
  globo.className = "globo";
  globo.hidden = true;
  globo.append(valor, nombre);
  document.body.append(globo);

  const mostrar = (marca) => {
    valor.textContent = marca.dataset.detalle;
    nombre.textContent = marca.dataset.nombre;
    globo.hidden = false;
    const caja = marca.getBoundingClientRect();
    const izquierda = caja.left + (caja.width - globo.offsetWidth) / 2;
    const maximo = window.innerWidth - globo.offsetWidth - 8;
    globo.style.left = `${Math.max(8, Math.min(izquierda, maximo))}px`;
    globo.style.top = `${Math.max(8, caja.top - globo.offsetHeight - 6)}px`;
  };
  const ocultar = () => { globo.hidden = true; };

  marcas.forEach((marca) => {
    marca.addEventListener("pointerenter", () => mostrar(marca));
    marca.addEventListener("pointerleave", ocultar);
    marca.addEventListener("focus", () => mostrar(marca));
    marca.addEventListener("blur", ocultar);
  });
  window.addEventListener("scroll", ocultar, { passive: true });
}
