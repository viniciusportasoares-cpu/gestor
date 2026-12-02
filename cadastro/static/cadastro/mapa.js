/*
  GR Tático - mapa de clientes (arquivo mapa.js).

  Usa o Leaflet (biblioteca de mapas) e o MarkerCluster (o "agrupador"):
  - de longe, clientes próximos viram uma bolinha com a quantidade
    (verde até 9, amarela de 10 a 99, vermelha 100 ou mais);
  - clicar na bolinha aproxima aquela região e ela se divide;
  - perto, cada cliente aparece como um círculo azul com uma casinha.
  Os pontos vêm da própria página, num <script type="application/json" id="dados-mapa">.
*/
(function () {
  "use strict";

  var caixaMapa = document.getElementById("mapa");
  if (!caixaMapa) return;
  if (typeof L === "undefined" || !L.markerClusterGroup) {
    // sem internet, o Leaflet não carrega
    document.getElementById("mapa-sem-internet").hidden = false;
    return;
  }

  var dados = JSON.parse(document.getElementById("dados-mapa").textContent);
  var CASA = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M12 3.2 2.5 11h2.7v9h5.3v-5.6h3v5.6h5.3v-9h2.7z"/></svg>';

  // ---------- O mapa ----------
  var mapa = L.map(caixaMapa, { zoomControl: false, attributionControl: true, minZoom: 4 })
    .setView([-23.58, -47.18], 10);   // começa entre Ibiúna e São Roque

  // Mapa do OpenStreetMap: gratuito e sem chave (API key).
  // A CARTO passou a exigir chave, por isso trocamos.
  // O OpenStreetMap só libera as imagens se souber de qual site vem o pedido.
  // O Django, por segurança, esconde essa informação; aqui liberamos só o
  // endereço do site (sem a página nem dados de cliente).
  var camada = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    referrerPolicy: "strict-origin-when-cross-origin",
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(mapa);
  camada.on("tileerror", function () { document.getElementById("mapa-sem-internet").hidden = false; });

  // ---------- Bolinhas (grupos de clientes) ----------
  function iconeGrupo(grupo) {
    var n = grupo.getChildCount();
    var cor = n >= 100 ? "vermelho" : n >= 10 ? "amarelo" : "verde";
    var tamanho = n >= 100 ? 50 : n >= 10 ? 42 : 34;
    return L.divIcon({
      html: "<span>" + n + "</span>",
      className: "grupo-mapa grupo-" + cor,
      iconSize: L.point(tamanho, tamanho),
    });
  }
  var agrupador = L.markerClusterGroup({
    iconCreateFunction: iconeGrupo,
    showCoverageOnHover: false,   // não desenha a "área" ao passar o mouse
    spiderfyOnMaxZoom: true,      // clientes no mesmo lugar se abrem em leque
    maxClusterRadius: 55,
  });

  // ---------- Um marcador por cliente ----------
  function texto(tag, conteudo, classe) {
    var el = document.createElement(tag);
    el.textContent = conteudo;
    if (classe) el.className = classe;
    return el;
  }
  function popup(p) {
    // montado com textContent: nome e endereço nunca viram HTML
    var caixa = document.createElement("div");
    caixa.className = "popup-cliente";
    var titulo = document.createElement("a");
    titulo.href = p.url;
    titulo.textContent = p.nome;
    titulo.className = "popup-nome";
    caixa.appendChild(titulo);
    caixa.appendChild(texto("p", "Conta " + (p.conta || "sem número") + " · " + p.grupo_nome, "popup-linha"));
    caixa.appendChild(texto("p", p.endereco, "popup-endereco"));
    if (p.mensalidade) caixa.appendChild(texto("p", "Mensalidade: " + p.mensalidade, "popup-linha"));
    if (p.aproximado) caixa.appendChild(texto("p", "Local aproximado: " + p.precisao.toLowerCase(), "popup-aviso"));
    var link = document.createElement("a");
    link.href = p.url;
    link.textContent = "Abrir a ficha →";
    link.className = "popup-link";
    caixa.appendChild(link);
    return caixa;
  }

  var marcadores = dados.pontos.map(function (p) {
    var m = L.marker([p.lat, p.lon], {
      icon: L.divIcon({
        html: CASA,
        className: "pino-cliente" + (p.aproximado ? " aproximado" : ""),
        iconSize: L.point(30, 30),
      }),
      title: p.nome + (p.conta ? " (" + p.conta + ")" : ""),
      keyboard: true,
    });
    m.bindPopup(popup(p), { maxWidth: 280 });
    m.dados = p;
    return m;
  });

  // ---------- Filtro por grupo (comércio, residência...) ----------
  function aplicarFiltro() {
    var marcados = {};
    var caixas = document.querySelectorAll(".filtro-grupo");
    caixas.forEach(function (c) { if (c.checked) marcados[c.value] = true; });
    agrupador.clearLayers();
    agrupador.addLayers(marcadores.filter(function (m) {
      return !caixas.length || marcados[m.dados.grupo];
    }));
  }
  document.querySelectorAll(".filtro-grupo").forEach(function (c) { c.addEventListener("change", aplicarFiltro); });
  aplicarFiltro();
  mapa.addLayer(agrupador);

  function reajustar() {
    if (marcadores.length) mapa.fitBounds(L.featureGroup(marcadores).getBounds(), { padding: [40, 40] });
  }

  // ---------- Barra de controles (como a do Sigma) ----------
  document.querySelectorAll(".mapa-controles button").forEach(function (b) {
    b.addEventListener("click", function () {
      var acao = b.dataset.acao;
      if (acao === "mais") mapa.zoomIn();
      else if (acao === "menos") mapa.zoomOut();
      else reajustar();
    });
  });

  // ---------- Painel "Por região": clicar leva o mapa até a cidade ----------
  document.querySelectorAll(".regiao").forEach(function (botao) {
    botao.addEventListener("click", function () {
      var chave = botao.dataset.cidade;
      var daCidade = marcadores.filter(function (m) { return m.dados.cidade_chave === chave; });
      if (daCidade.length) mapa.fitBounds(L.featureGroup(daCidade).getBounds(), { padding: [50, 50], maxZoom: 15 });
      var lista = botao.parentElement.querySelector(".bairros");
      var aberto = botao.getAttribute("aria-expanded") === "true";
      document.querySelectorAll(".regiao").forEach(function (o) {
        o.setAttribute("aria-expanded", "false");
        var l = o.parentElement.querySelector(".bairros");
        if (l) l.hidden = true;
      });
      if (lista && !aberto) { lista.hidden = false; botao.setAttribute("aria-expanded", "true"); }
    });
  });

  // ---------- Abrir num cliente (vem da ficha: ?conta=7600) ----------
  var foco = dados.foco && marcadores.filter(function (m) { return m.dados.conta === dados.foco; })[0];
  if (foco) {
    agrupador.zoomToShowLayer(foco, function () { foco.openPopup(); });
  } else {
    reajustar();
  }
})();
