/*
  GR Tático - planeta digital da tela de entrada (arquivo planeta.js).

  Uma Terra feita de milhares de pontinhos, girando devagar, com "nós" azuis brilhando
  em cidades do mundo e uma rede de linhas finas ligando os nós. Ibiúna aparece em vermelho.
  Sem biblioteca: só matemática no <canvas>.

  1. TERRA: um mapa do mundo em 720 x 360 (meio grau por pixel), guardado em texto curto:
     para cada linha do mapa, os trechos de terra ("início.tamanho", em hexadecimal).
  2. Espalhamos pontos pela esfera e guardamos os que caem em terra.
  3. A cada quadro, giramos a esfera e projetamos os pontos na tela (projeção ortográfica).
     Ponto atrás do planeta não aparece; a "luz" deixa mais claro o lado de cima à esquerda.
  Quem prefere menos movimento (configuração do sistema) vê o planeta parado.
*/
(function () {
  "use strict";

  var canvas = document.getElementById("planeta");
  if (!canvas || !canvas.getContext) return;
  var ctx = canvas.getContext("2d");
  var RAD = Math.PI / 180;

  // ---------- Mapa do mundo (terra = 1) ----------
  var TERRA = "|||||||||||||12c.1|c8.1,11d.13|c1.f,10e.26|b9.1f,f0.47|b2.2d,eb.50|aa.94|ab.97|ad.98|ae.97|af.95|b0.26,d8.6c|b2.21,d6.6e,238.1|b3.11,d9.6b,234.9|b4.1,dc.67,22f.12|df.64,22b.1a|e2.60,226.23|f4.4d,222.28|f5.4b,21e.2c|f6.4a,21a.31|f7.48,216.35|bc.d,f7.47,209.43,266.1|88.1,bb.13,f8.45,1f2.8,206.62|83.a,ba.18,f9.44,1f1.9,203.66,280.1|7f.13,b8.1f,fa.42,1f0.a,200.6a,275.16|30.1,7a.1c,b7.22,fb.41,1ef.c,1ff.96|2c.b,7b.20,ac.1,b6.26,fb.41,19c.1,1ef.c,1ff.9d|28.15,7b.24,ab.4,bb.23,fc.3f,194.d,1ee.d,1fe.a4|24.41,7c.21,a9.7,bf.22,fc.3f,18c.19,1ed.e,1fd.c0|22.4f,85.17,a8.a,be.1,c4.1f,fd.39,18a.1d,1b0.1,1ec.e1|0.1,20.5a,8f.b,a7.c,b9.7,c7.1e,fd.35,188.2b,1e8.e8|0.4,1e.65,98.1,a5.1c,ca.1d,fe.2f,186.30,1c0.13,1e0.1,1e4.ec|0.7,1c.a6,ce.1b,fe.2b,185.33,1c0.15,1db.f5|0.a,1d.a6,d1.1a,ff.28,184.37,1bf.111|0.d,1e.a6,d4.19,ff.25,183.37,1bf.111|0.16,1f.a6,d2.1a,100.22,13c.d,182.27,1be.112|0.14,1e.a5,d1.1a,100.1f,13a.11,181.14,196.14,1bc.114|0.13,1c.a5,cf.1a,101.1c,138.14,180.14,199.12,1bb.115|0.11,21.9e,ce.1a,101.1b,139.15,17e.15,19c.10,1b9.117|f.1,26.97,cc.1b,102.19,13a.11,17d.15,19a.17,1b6.116|22.99,d2.13,102.17,13b.d,17b.15,198.1b,1b4.117|1e.9b,d8.c,103.15,144.1,178.16,196.135|1d.9a,dc.6,104.13,176.17,194.136|1c.99,e0.1,105.11,173.1a,194.135|1b.98,cd.1,106.f,173.19,193.134|1d.94,cd.c,107.d,172.1a,193.131|1e.91,cd.d,108.b,172.19,193.12f|21.1f,46.68,cd.e,10c.6,172.1a,195.12a|24.19,4a.63,cd.f,e6.1,110.1,173.19,1a1.11c|25.15,54.59,cd.10,e3.5,173.1a,199.117|25.14,56.56,cd.11,e1.8,15e.4,173.9,17e.e,199.ec,296.1,29f.10|26.11,59.54,cd.1d,15d.6,176.5,17e.d,199.e9,2a0.d|25.11,5b.53,cd.1d,15c.8,178.1,17d.d,198.e9,2a1.b|24.11,5d.52,cd.1e,15b.9,17b.4,180.9,198.e8,2a1.9|23.e,5e.52,ce.1e,15c.8,178.6,180.8,198.e8,2a0.9|22.b,60.54,ce.1f,15c.9,178.5,181.5,193.ec,2a0.8|21.8,61.58,ce.20,15e.7,178.5,181.4,193.eb,29f.9|20.5,62.5d,ce.21,159.1,160.6,178.5,193.ea,29f.8|1f.1,62.63,cd.23,158.5,161.6,178.5,18e.ef,29f.8|63.62,cd.24,156.6,161.7,179.4,189.f3,2a0.6|64.61,cc.26,154.8,161.7,179.b,185.f6,2a0.5|65.60,cc.28,154.8,15f.a,176.10c,2a0.5|66.5f,cb.2a,154.8,15e.e,171.111,2a0.4|67.5e,ca.2c,154.9,15f.d,170.113,2a0.4|68.5f,ca.2d,154.17,170.113,2a1.2|69.8c,161.a,16f.113,2a1.2|6b.89,15f.c,16d.115,2a1.1|6c.86,15e.2,16b.117|6e.83,15c.2,169.119|70.77,167.11a|72.73,165.11c|6e.75,162.11f|6f.72,15f.121|6f.70,161.11e|70.6d,162.6a,1d3.ab|70.6f,164.66,1d3.aa|70.71,f0.1,165.40,1a7.21,1d3.a9|70.73,ed.3,165.1c,184.20,1a9.1d,1d4.a7,282.1|70.75,eb.4,165.1c,185.1e,1aa.5,1b4.12,1d4.a6,282.4|6f.7b,164.1e,186.1d,1ab.1,1b6.10,1cf.aa,281.7|6f.76,158.1,164.14,17c.6,187.1b,1b7.f,1d0.a8,281.a|6f.6e,157.1c,17d.6,189.19,1b8.e,1d0.a7,281.9|6f.6e,155.1a,17e.6,18b.16,1b9.d,1d1.a0,281.8|6f.6d,155.1a,17f.6,18c.15,1ba.e,1d1.9d,280.8|6f.6d,155.1a,181.6,18e.13,1aa.7,1bb.e,1d2.9b,280.7|70.6a,156.16,17b.1,182.7,18e.11,1a2.11,1b8.12,1d3.9a,280.1|70.67,156.14,178.4,184.7,18f.3b,1d5.97,27f.5|70.65,156.13,178.4,186.8,18f.8,19c.2f,1d5.96,27f.5|71.63,156.13,179.3,187.6,190.6,19d.2e,1d5.85,261.9,27e.7|71.63,156.12,179.3,187.5,191.5,19d.2e,1d5.82,262.8,27e.7|72.61,156.13,179.1,187.4,191.6,19d.2d,1d4.81,262.7,27d.7|72.61,156.12,187.3,192.5,19c.2e,1d4.82,263.6,27d.7|73.5f,156.11,180.a,193.5,19d.2e,1d4.82,264.6,27b.8|73.5f,156.f,17c.1,184.3,193.4,19e.2e,1d4.8a,265.5,279.a|74.5e,156.e,16f.10,186.1,194.2,1a2.bb,265.6,278.a|74.5d,159.5,16a.14,194.1,1a4.6,1b0.ab,265.6,277.b|75.5c,15c.1,167.17,1af.ab,265.6,276.b|75.5c,15c.21,1af.aa,264.7,270.11|76.5b,15b.22,1af.a9,264.3,26f.f|79.56,15b.23,1af.a8,264.1,26e.b|7b.52,159.25,1ae.aa,26c.b|7c.50,156.29,1ae.ab,26c.2,270.1|7c.4f,156.2d,196.1,1ae.ac,26c.4|7d.4c,155.32,190.9,1ae.ac,26c.4|7e.4a,155.34,190.b,1ad.ae,26d.2|7e.49,154.37,18f.10,1a8.b3,26e.1|7f.48,154.39,18f.cd|7f.48,154.108|80.35,c0.7,154.75,1cd.8f|81.2a,b3.1,c1.7,153.76,1cd.8f|82.27,c1.7,151.5c,1ae.1b,1ce.8e|82.26,c2.6,150.5d,1ae.1b,1ce.8e|83.5,89.1d,c2.6,14e.5e,1af.1b,1cf.8c|84.5,8a.1c,c3.5,14d.5f,1af.1c,1d1.8a|84.6,8b.1b,c3.5,14d.60,1b0.1d,1d3.4,1d9.81|85.5,8c.1a,c4.5,14c.61,1b0.1d,1d5.1,1d8.82|86.5,8d.19,c4.5,14b.62,1b1.1c,1d7.2,1da.7f|86.6,8e.18,c5.4,14a.64,1b1.1d,1d6.3,1e3.74,25a.1|87.5,8f.17,14a.64,1b2.1c,1d5.4,1ee.68,25a.2|88.5,90.16,149.66,1b4.1c,1d4.6,1ef.66,259.3|8a.3,91.15,148.67,1b5.26,1f0.64,259.2|8b.3,92.13,148.68,1b5.29,1f2.61,258.3|93.12,c4.1,147.69,1b5.2a,1f4.5e,258.3|94.11,c1.8,147.6a,1b6.2a,1f2.5a,259.1|94.11,be.10,147.6b,1b6.29,1f3.27,21f.2a,259.1|94.12,ba.1,be.1,c9.7,146.6c,1b6.29,1f4.3,1f9.1f,220.26|95.11,b3.8,cb.7,146.6d,1b7.27,1f5.1,1f9.1e,220.20|95.12,b3.8,cc.8,146.6d,1b8.26,1f9.1d,221.1e,245.1|95.13,b3.7,cd.1,d8.1,147.6d,1b8.25,1f9.1d,223.1b,243.4|97.11,b2.8,d6.6,147.6d,1b9.24,1f9.1a,224.19,241.5|99.10,b0.a,d5.b,147.6e,1ba.22,1f9.19,225.17,242.3|9b.1f,d3.a,147.6e,1ba.1e,1f9.18,225.18,243.1,259.4|9c.1e,da.1,147.6f,1bb.1c,1fa.15,225.18,259.4|9e.1b,147.6f,1bc.19,1fa.14,225.19,259.4|a0.19,147.70,1bc.18,1fa.13,224.1a,258.5|a4.14,147.70,1bd.15,1fb.10,224.4,22c.13,258.5|a7.16,146.72,1bd.14,1fb.e,224.1,22c.14,258.6|ad.12,146.72,1bd.11,1fc.d,22c.14,258.6|af.13,145.74,1bd.f,1fc.d,22c.15,259.6|b0.12,145.75,1be.d,1fd.c,22c.15,259.6|b1.11,145.76,1be.c,1fd.c,22c.16,25b.5|b5.d,146.76,1bf.5,1fd.c,22c.16,25e.2|b8.9,146.77,1bf.1,1fe.b,22c.17,260.1|b9.8,d9.1,146.79,1fe.b,22c.4,234.f|bb.6,d8.3,147.78,1ce.1,1ff.9,22c.4,235.e|bc.5,d6.7,149.77,1c7.8,1ff.9,22c.4,235.c|bc.5,d1.1d,14a.76,1c5.a,1ff.9,22c.4,236.a|bc.6,d1.1e,14b.84,200.8,22c.3,239.5|bc.7,d0.1f,14c.82,200.7,208.1,22d.2,239.4|be.6,c9.1,d0.20,14d.81,201.5,208.3,22d.2,23a.2|c1.b,cf.21,14e.7f,201.4,207.4,22d.3,23a.1,264.1|c3.2e,14e.7f,203.1,207.4,22d.3,262.3|c6.2c,14f.7d,207.5,22e.3,25f.6|c8.2b,150.7c,207.5,22e.3,25e.8|cd.28,151.7a,207.4,22f.5,252.1,25c.a|cd.29,152.79,207.2,22f.6,251.3,260.6|cd.30,154.16,172.58,207.1,226.1,230.5,250.6,262.1|cd.32,155.12,173.57,227.5,230.6,24f.8|cd.33,157.c,174.55,227.6,230.6,24d.8|cd.35,159.1,175.54,228.6,231.6,24c.8|cd.36,17a.4e,228.6,231.6,24b.9|cc.37,17b.4c,229.6,232.6,24a.b|cc.38,17b.4c,22b.5,232.6,248.d|cb.39,17b.4b,22c.5,233.5,247.e|cb.3a,17b.4a,22d.5,235.4,243.12|ca.3c,17b.49,22e.5,236.3,242.14,262.1|c9.3d,17b.48,22e.6,242.14,258.a|c8.3f,17b.47,22f.6,242.12,258.9|c8.3f,17b.46,230.6,243.10,257.6|c7.41,17a.46,230.7,243.10,257.8,274.1|c7.48,17a.44,231.7,243.f,257.6,271.8|c6.4b,17b.41,232.7,243.f,256.5,26e.f|c6.4d,17c.3f,232.8,244.e,256.6,26f.11|c6.4f,17c.3e,233.9,244.e,255.7,26f.14|c7.51,17d.3d,233.a,24c.5,255.8,26f.17|c7.54,17e.3b,234.9,24e.3,255.5,25b.3,270.1a|c7.55,17f.39,234.9,250.1,256.4,25b.3,270.1b|c6.58,17f.39,236.6,256.4,25c.3,277.14|c6.59,180.37,237.5,257.3,279.13|c5.5b,180.37,239.3,257.3,27a.13|c5.5d,180.37,240.7,27b.15|c7.5c,180.37,23a.f,27b.15|c8.5b,181.37,23c.10,27c.14|c9.5a,181.37,240.e,27c.14|c9.5a,182.36,244.9,27c.c,28b.5|ca.59,182.36,24c.1,27f.9,28d.4|cb.58,182.37,282.5,28f.3|cb.57,182.37,292.2|cc.54,183.37,294.1|cc.53,183.37,285.1|cd.51,183.37,285.1|cd.50,183.37,271.1,284.3|ce.4f,182.38,1ca.1,26e.c,284.3|ce.4e,182.38,1c9.2,26d.d,283.4|cf.4d,181.39,1c9.3,26c.d,283.4|cf.4c,181.39,1c8.4,265.1,26c.d,283.5|d0.4b,180.3a,1c7.5,264.4,26b.d,283.5|d1.4a,180.3a,1c6.6,264.14,283.8|d1.4a,180.39,1c5.8,263.16,283.8|d2.48,180.39,1c4.9,262.19,283.8|d4.46,17f.39,1c3.a,25e.1e,283.8|d7.43,17f.39,1c1.b,25d.21,282.9|d9.41,17f.36,1c0.c,25c.23,282.a|da.40,17f.34,1c0.c,25c.30|da.40,180.32,1c0.b,25b.31|db.3e,180.32,1c0.b,25a.33|db.3e,181.30,1c0.b,259.34|db.3d,181.30,1c0.b,257.38|db.3d,182.2e,1c0.a,256.3b|db.3d,182.2e,1bf.b,251.42|db.3c,183.2c,1bf.b,24f.45|db.3c,183.2c,1be.b,24e.46|db.3b,184.2b,1be.b,24c.49|db.3b,184.2b,1bf.9,24a.4c|db.3a,185.2b,1bf.9,24a.4d|db.33,185.2b,1bf.9,24b.4d|db.32,186.2a,1c0.7,24b.4e|db.30,186.28,1c1.6,24b.4f|db.2f,186.26,1c1.4,24b.50|da.2f,186.24,1c2.1,24c.4f|da.2e,187.23,24c.4f|da.2e,187.23,24c.4f|da.2e,187.22,24d.4f|d9.2e,188.21,24d.4f|d9.2e,188.21,24d.4f|d9.2e,189.20,24d.4f|d9.2d,189.1f,24e.4e|d9.2d,18a.1d,24e.4d|d9.2c,18a.1d,24e.4d|d9.2b,18b.1b,24e.4d|d9.2b,18b.1a,24e.4c|d9.2a,18c.18,24e.4c|d9.29,18c.16,24e.17,271.28|d9.28,18c.15,24e.15,274.24|d8.28,18c.14,24e.14,275.23|d8.27,18c.12,24e.12,276.5,27c.1b|d7.26,18c.7,19b.1,24f.9,277.3,27c.1b,2c1.1|d7.24,190.1,250.5,278.1,27d.19,2c2.1|d7.21,251.1,27d.19,2c2.2|d6.20,27e.17,2c3.2|d6.20,27e.17,2c3.3|d5.21,27f.15,2c4.3|d5.21,27f.13,2c4.3|d5.21,280.11,2c5.9|d5.21,284.c,2c4.9|d5.1c,287.7,2c4.9|d5.18,28c.1,2c3.9|d4.19,2c6.5|d4.18,2c6.4|d4.18,289.8,2c1.1,2c5.4|d4.13,289.8,2c0.8|d4.13,28a.7,2bf.5,2c6.1|d4.14,28a.7,2be.6|d4.14,28b.6,2bd.6|d4.14,28b.6,2bb.8|d4.13,28c.1,2ba.7|d4.13,2b8.7|d4.12,2b7.7|d3.13,2b7.6|d3.12,2b6.7|d3.10,2b5.7|d3.f,2ba.1|d2.11|d2.12|d2.13|d1.13|d1.11|d2.f|d2.e|d3.c|d3.c|d4.a|d4.a|d5.a|d5.b|d7.a|d9.9|da.9|dc.8|||||||||||||||||||||||||||||||||||||||||||||||||||||||||||||||||||||";
  var LARG = 720, ALT = 360;
  var mapa = new Uint8Array(LARG * ALT);
  TERRA.split("|").forEach(function (linha, y) {
    if (!linha) return;
    linha.split(",").forEach(function (trecho) {
      var p = trecho.split(".");
      var ini = parseInt(p[0], 16), tam = parseInt(p[1], 16);
      for (var x = ini; x < ini + tam; x++) mapa[y * LARG + x] = 1;
    });
  });
  function eTerra(lat, lon) {
    var x = Math.floor((lon + 180) * 2), y = Math.floor((90 - lat) * 2);
    if (x < 0 || x >= LARG || y < 0 || y >= ALT) return false;
    return mapa[y * LARG + x] === 1;
  }

  function xyz(lat, lon) {
    return [Math.cos(lat * RAD) * Math.cos(lon * RAD), Math.sin(lat * RAD), Math.cos(lat * RAD) * Math.sin(lon * RAD)];
  }

  // ---------- Pontos da terra e do mar ----------
  var terra = [], mar = [];
  // tela pequena (celular) usa menos pontos, para não pesar
  var PASSO = (Math.min(canvas.clientWidth, canvas.clientHeight) < 500) ? 0.9 : 0.58;
  for (var lat = -58; lat <= 83; lat += PASSO) {
    var passoLon = PASSO / Math.max(Math.cos(lat * RAD), 0.2);
    var desloca = (Math.round(lat / PASSO) % 2) * passoLon / 2;   // fileiras alternadas, como uma trama
    for (var lon = -180 + desloca; lon < 180; lon += passoLon) {
      if (eTerra(lat, lon)) terra.push(xyz(lat, lon));
    }
  }
  for (var la = -75; la <= 80; la += 3.2) {
    var pl = 3.2 / Math.max(Math.cos(la * RAD), 0.2);
    for (var lo = -180; lo < 180; lo += pl) if (!eTerra(la, lo)) mar.push(xyz(la, lo));
  }

  // ---------- Nós (cidades) e a rede de linhas ----------
  var BASE = { lat: -23.66, lon: -47.22 };  // Ibiúna
  var NOS = [
    [-23.55, -46.63], [-22.9, -43.2], [-15.8, -47.9], [-3.7, -38.5], [-12.97, -38.5], [-30.0, -51.2],
    [-34.6, -58.4], [-33.45, -70.67], [-12.05, -77.04], [4.71, -74.07], [10.5, -66.9],
    [19.43, -99.13], [25.76, -80.19], [40.71, -74.0], [41.88, -87.63], [34.05, -118.24], [49.28, -123.12], [43.65, -79.38],
    [64.15, -21.94], [38.72, -9.14], [40.42, -3.7], [51.5, -0.12], [48.86, 2.35], [52.52, 13.4], [41.9, 12.5], [59.33, 18.07], [55.75, 37.62],
    [33.57, -7.59], [14.72, -17.47], [6.52, 3.37], [5.6, -0.19], [30.04, 31.24], [9.03, 38.74], [-1.29, 36.82], [-4.3, 15.3],
    [-8.84, 13.23], [-26.2, 28.05], [-33.92, 18.42], [-18.9, 47.5],
    [41.0, 28.98], [25.2, 55.27], [24.7, 46.7], [28.6, 77.2], [19.08, 72.88], [13.08, 80.27], [1.35, 103.82], [13.75, 100.5],
    [39.9, 116.4], [31.23, 121.47], [22.3, 114.17], [35.68, 139.69], [37.57, 126.98], [-6.2, 106.85], [14.6, 120.98],
    [-33.87, 151.21], [-37.81, 144.96], [-31.95, 115.86], [-36.85, 174.76]
  ].map(function (c) { return { lat: c[0], lon: c[1], p: xyz(c[0], c[1]), brilho: Math.random() * Math.PI * 2 }; });

  function angulo(a, b) {
    return Math.acos(Math.max(-1, Math.min(1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2])));
  }
  function arco(A, B, passos, subida) {
    var omega = angulo(A, B), s = Math.sin(omega) || 1, lista = [];
    for (var i = 0; i <= passos; i++) {
      var t = i / passos, k1 = Math.sin((1 - t) * omega) / s, k2 = Math.sin(t * omega) / s;
      var h = 1 + Math.sin(Math.PI * t) * subida;
      lista.push([(k1 * A[0] + k2 * B[0]) * h, (k1 * A[1] + k2 * B[1]) * h, (k1 * A[2] + k2 * B[2]) * h]);
    }
    return lista;
  }

  // Cada nó liga com os 3 mais próximos: forma a "rede"
  var LINHAS = [], jaTem = {};
  NOS.forEach(function (n, i) {
    var perto = NOS.map(function (m, j) { return { j: j, d: angulo(n.p, m.p) }; })
      .filter(function (x) { return x.j !== i; })
      .sort(function (a, b) { return a.d - b.d; })
      .slice(0, 3);
    perto.forEach(function (x) {
      var chave = Math.min(i, x.j) + "-" + Math.max(i, x.j);
      if (jaTem[chave]) return;
      jaTem[chave] = true;
      LINHAS.push({ pts: arco(n.p, NOS[x.j].p, 24, 0.02 + 0.05 * x.d / Math.PI) });
    });
  });
  // Ibiúna liga com cidades grandes de outros continentes (com pulsos de luz)
  var BASE_P = xyz(BASE.lat, BASE.lon);
  var DESTINOS = [[40.71, -74.0], [38.72, -9.14], [51.5, -0.12], [6.52, 3.37], [-33.92, 18.42], [25.2, 55.27], [35.68, 139.69], [19.43, -99.13], [-33.45, -70.67]];
  var ROTAS = DESTINOS.map(function (c, i) {
    var p = xyz(c[0], c[1]);
    return { pts: arco(BASE_P, p, 70, 0.03 + 0.1 * angulo(BASE_P, p) / Math.PI), fase: i / DESTINOS.length };
  });

  // ---------- Tela ----------
  var W, H, R, CX, CY;
  function medir() {
    var escala = window.devicePixelRatio || 1;
    var caixa = canvas.getBoundingClientRect();
    W = caixa.width; H = caixa.height;
    canvas.width = Math.round(W * escala);
    canvas.height = Math.round(H * escala);
    ctx.setTransform(escala, 0, 0, escala, 0, 0);
    R = Math.min(W * 0.44, H * 0.42);
    CX = W * 0.5; CY = H * 0.46;
  }

  var INCLINACAO = 4 * RAD;          // um pouco de cima do Equador
  var giro = (90 + 30) * RAD;        // começa com o Atlântico de frente: Brasil e África
  var LUZ = [-0.45, 0.5, 0.74];      // de onde vem a luz (cima, à esquerda, de frente)

  function projetar(p) {
    var x = p[0] * Math.cos(giro) - p[2] * Math.sin(giro);
    var z = p[0] * Math.sin(giro) + p[2] * Math.cos(giro);
    var y2 = p[1] * Math.cos(INCLINACAO) + z * Math.sin(INCLINACAO);
    var z2 = -p[1] * Math.sin(INCLINACAO) + z * Math.cos(INCLINACAO);
    return { x: CX - x * R, y: CY - y2 * R, z: z2, sx: -x, sy: y2 };
  }

  // pontos da terra separados em 8 "tons", para trocar de cor poucas vezes por quadro
  var TONS = 8;
  var baldes = [];
  for (var b = 0; b < TONS; b++) baldes.push([]);

  function desenhar(tempo) {
    var s = tempo / 1000;
    ctx.clearRect(0, 0, W, H);

    // brilho azul em volta (atmosfera)
    var halo = ctx.createRadialGradient(CX, CY, R * 0.96, CX, CY, R * 1.16);
    halo.addColorStop(0, "rgba(70, 150, 255, 0.55)");
    halo.addColorStop(0.35, "rgba(50, 120, 230, 0.18)");
    halo.addColorStop(1, "rgba(40, 100, 220, 0)");
    ctx.fillStyle = halo;
    ctx.beginPath(); ctx.arc(CX, CY, R * 1.16, 0, Math.PI * 2); ctx.fill();

    // o oceano
    var oceano = ctx.createRadialGradient(CX - R * 0.4, CY - R * 0.45, R * 0.05, CX, CY, R);
    oceano.addColorStop(0, "#0d2547");
    oceano.addColorStop(0.7, "#071630");
    oceano.addColorStop(1, "#0a2a5c");
    ctx.fillStyle = oceano;
    ctx.beginPath(); ctx.arc(CX, CY, R, 0, Math.PI * 2); ctx.fill();

    // pontinhos do mar
    ctx.fillStyle = "rgba(120, 170, 255, 0.16)";
    for (var m = 0; m < mar.length; m++) {
      var q = projetar(mar[m]);
      if (q.z > 0.05) ctx.fillRect(q.x, q.y, 1, 1);
    }

    // terra: cada ponto num "tom" conforme a luz
    for (b = 0; b < TONS; b++) baldes[b].length = 0;
    for (var i = 0; i < terra.length; i++) {
      var p = projetar(terra[i]);
      if (p.z <= 0) continue;
      var luz = Math.max(0, p.sx * LUZ[0] + p.sy * LUZ[1] + p.z * LUZ[2]);
      var tom = Math.min(TONS - 1, Math.floor((0.25 + 0.75 * luz) * TONS * Math.min(1, p.z * 3)));
      baldes[tom].push(p.x, p.y);
    }
    for (b = 0; b < TONS; b++) {
      var lista = baldes[b];
      if (!lista.length) continue;
      var a = (0.35 + 0.65 * (b + 1) / TONS).toFixed(2);
      ctx.fillStyle = "rgba(255, 232, 214," + a + ")";
      var t = PASSO < 0.7 ? (b > 4 ? 1.45 : 1.2) : (b > 4 ? 1.7 : 1.4);
      for (var k = 0; k < lista.length; k += 2) ctx.fillRect(lista[k] - t / 2, lista[k + 1] - t / 2, t, t);
    }

    // a rede: linhas finas entre os nós vizinhos
    ctx.lineWidth = 0.8;
    LINHAS.forEach(function (l) {
      var proj = l.pts.map(projetar);
      for (var j = 1; j < proj.length; j++) {
        var zz = Math.min(proj[j].z, proj[j - 1].z);
        if (zz <= 0) continue;
        ctx.strokeStyle = "rgba(210, 236, 255," + (0.45 * Math.min(1, zz * 2)).toFixed(3) + ")";
        ctx.beginPath(); ctx.moveTo(proj[j - 1].x, proj[j - 1].y); ctx.lineTo(proj[j].x, proj[j].y); ctx.stroke();
      }
    });

    // rotas que saem de Ibiúna, com um pulso correndo
    ROTAS.forEach(function (r) {
      var proj = r.pts.map(projetar);
      ctx.lineWidth = 1;
      for (var j = 1; j < proj.length; j++) {
        var zz = Math.min(proj[j].z, proj[j - 1].z);
        if (zz <= 0) continue;
        ctx.strokeStyle = "rgba(255, 120, 120," + (0.5 * Math.pow(Math.min(1, zz * 1.6), 2)).toFixed(3) + ")";
        ctx.beginPath(); ctx.moveTo(proj[j - 1].x, proj[j - 1].y); ctx.lineTo(proj[j].x, proj[j].y); ctx.stroke();
      }
      var pos = (s * 0.16 + r.fase) % 1;
      var pulso = proj[Math.floor(pos * (proj.length - 1))];
      if (pulso.z > 0.15) brilho(pulso.x, pulso.y, 6, "255, 200, 200", 1);
    });

    // os nós: pontos azuis brilhando (cada um pisca no seu ritmo)
    NOS.forEach(function (n) {
      var p = projetar(n.p);
      if (p.z <= 0.02) return;
      var forca = Math.min(1, p.z * 2.5) * (0.75 + 0.25 * Math.sin(s * 1.6 + n.brilho));
      brilho(p.x, p.y, 9, "80, 210, 255", forca);
      ctx.fillStyle = "rgba(225, 250, 255," + forca.toFixed(2) + ")";
      ctx.beginPath(); ctx.arc(p.x, p.y, 1.8, 0, Math.PI * 2); ctx.fill();
    });

    // Ibiúna: vermelho, pulsando
    var bp = projetar(BASE_P);
    if (bp.z > 0) {
      var raio = 5 + 4 * (0.5 + 0.5 * Math.sin(s * 2.5));
      brilho(bp.x, bp.y, 16, "255, 60, 60", 0.9);
      ctx.strokeStyle = "rgba(255, 90, 90, 0.7)";
      ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.arc(bp.x, bp.y, raio + 3, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = "#ff4646";
      ctx.beginPath(); ctx.arc(bp.x, bp.y, 3.6, 0, Math.PI * 2); ctx.fill();
    }
  }

  function brilho(x, y, r, cor, forca) {
    var g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, "rgba(" + cor + "," + forca.toFixed(2) + ")");
    g.addColorStop(1, "rgba(" + cor + ",0)");
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
  }

  var parado = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var anterior = null;
  function quadro(tempo) {
    if (anterior !== null && !parado) giro += (tempo - anterior) * 0.000045;  // uma volta a cada ~2,3 min
    anterior = tempo;
    desenhar(tempo);
    if (!parado && !document.hidden) requestAnimationFrame(quadro);
  }
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && !parado) { anterior = null; requestAnimationFrame(quadro); }
  });
  window.addEventListener("resize", function () { medir(); desenhar(performance.now()); });

  medir();
  requestAnimationFrame(quadro);
})();
