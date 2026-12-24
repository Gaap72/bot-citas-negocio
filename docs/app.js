// SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
// SPDX-License-Identifier: MIT
// https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938

(() => {
  "use strict";

  // Mismos datos de negocio.ejemplo.json (copiados para funcionar sin backend ni red).
  const NEGOCIO = {
    nombre: "Barbería Ejemplo",
    direccion: "Av. Principal s/n, Col. Centro, Mérida, Yucatán",
    desfase_utc: "-06:00",
    desfase_minutos: -360,
    horario: {
      lunes: [
        { inicio: "10:00", fin: "14:00" },
        { inicio: "16:00", fin: "20:00" }
      ],
      martes: [
        { inicio: "10:00", fin: "14:00" },
        { inicio: "16:00", fin: "20:00" }
      ],
      miercoles: [
        { inicio: "10:00", fin: "14:00" },
        { inicio: "16:00", fin: "20:00" }
      ],
      jueves: [
        { inicio: "10:00", fin: "14:00" },
        { inicio: "16:00", fin: "20:00" }
      ],
      viernes: [
        { inicio: "10:00", fin: "14:00" },
        { inicio: "16:00", fin: "20:00" }
      ],
      sabado: [
        { inicio: "09:00", fin: "15:00" }
      ],
      domingo: []
    },
    festivos: [
      "2026-01-01",
      "2026-05-01",
      "2026-09-16",
      "2026-12-25",
      "2027-01-01",
      "2027-05-01",
      "2027-09-16",
      "2027-12-25"
    ],
    servicios: [
      { id: "corte", nombre: "Corte clásico", nombreEn: "Classic haircut", duracion_min: 30, precio_mxn: 180 },
      { id: "barba", nombre: "Arreglo de barba", nombreEn: "Beard trim", duracion_min: 30, precio_mxn: 130 },
      { id: "combo", nombre: "Corte y barba", nombreEn: "Haircut & beard", duracion_min: 45, precio_mxn: 280 },
      { id: "infantil", nombre: "Corte infantil", nombreEn: "Kids haircut", duracion_min: 30, precio_mxn: 140 }
    ],
    intervalo_huecos_min: 30,
    antelacion_minima_min: 60,
    dias_maximos_adelante: 14,
    horas_minimas_cancelacion: 3
  };

  // Mapeo de getUTCDay() (0=domingo .. 6=sabado) a claves de horario.
  const CLAVES_DIA = ["domingo", "lunes", "martes", "miercoles", "jueves", "viernes", "sabado"];

  const I18N = {
    es: {
      tituloApp: "Bot de Citas — Barbería Ejemplo",
      subtituloApp: "Simulación interactiva del flujo de Telegram y la agenda del dueño",
      verRepo: "Ver código en GitHub",
      avisoEtiqueta: "SIMULACIÓN",
      avisoTexto:
        "Esta página es una simulación local en tu navegador usando las mismas reglas de horarios y datos de negocio.ejemplo.json. El bot real funciona en Telegram y requiere un token propio generado con @BotFather.",
      chatHeading: "Barbería Ejemplo · Bot",
      chatStatus: "bot de citas · UTC-06:00",
      btnReiniciar: "Reiniciar /start",
      placeholderInput: "Escribe /start o usa los botones...",
      btnEnviar: "Enviar",
      ownerHeading: "Vista del dueño",
      ownerSubtitle: "Agenda diaria y avisos instantáneos que recibiría en Telegram",
      agendaTitulo: "Agenda del día",
      btnBloquear: "Bloquear 12:00–13:00 (este día)",
      btnLimpiarBloqueos: "Quitar bloqueos del día",
      avisosTitulo: "Avisos al dueño (ADMIN_CHAT_ID)",
      reglasTitulo: "Reglas activas (negocio.ejemplo.json)",
      footer: "Proyecto público de portafolio (MIT) · Solo biblioteca estándar de Python + SQLite.",
      diasCortos: ["Dom", "Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"],
      diasLargos: ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"],
      mesesCortos: ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
      hoy: "Hoy",
      manana: "Mañana",
      cerrado: "Cerrado",
      menuAgendar: "Agendar cita",
      menuMisCitas: "Mis citas",
      menuUbicacion: "Ubicación y horario",
      volverMenu: "Menú principal",
      cambiarServicio: "Cambiar servicio",
      cambiarDia: "Cambiar día",
      cambiarHora: "Cambiar hora",
      confirmarCita: "Confirmar cita",
      cancelar: "Cancelar",
      agendarOtra: "Agendar nueva cita",
      bienvenida: "Hola. Bienvenido a <strong>Barbería Ejemplo</strong>.<br><br>Elige una opción para probar el bot:",
      ayudaTexto: "Usa los botones del menú o escribe <code>/start</code> para volver al inicio.",
      paso1: "<strong>Paso 1 de 4:</strong> Elige el servicio que deseas agendar:",
      paso2: (srv) =>
        `<strong>Paso 2 de 4:</strong> ${srv}<br>Elige un día con horarios disponibles:`,
      paso3: (srv, fechaTxt) =>
        `<strong>Paso 3 de 4:</strong> ${srv}<br>Día: <strong>${fechaTxt}</strong><br>Elige la hora:`,
      paso4: (srv, dur, fechaTxt, hora, precio, dir) =>
        `<strong>Paso 4 de 4: Confirma tu cita</strong><br><br>` +
        `Servicio: <strong>${srv}</strong> (${dur} min)<br>` +
        `Día: <strong>${fechaTxt}</strong><br>` +
        `Hora: <strong>${hora}</strong><br>` +
        `Precio: <strong>$${precio} MXN</strong><br>` +
        `Lugar: ${dir}`,
      sinDias: "Por ahora no hay días con horarios libres para este servicio.",
      huecoOcupado: "Ese horario acaba de ocuparse o ya no está disponible. Elige otra hora, por favor.",
      citaConfirmada: (id, srv, fechaTxt, hora, precio, dir, horasCanc) =>
        `<strong>Cita confirmada (#${id})</strong><br><br>` +
        `Gracias. Te esperamos en <strong>Barbería Ejemplo</strong>.<br><br>` +
        `Servicio: ${srv}<br>` +
        `Día: ${fechaTxt}<br>` +
        `Hora: ${hora}<br>` +
        `Precio: $${precio} MXN<br>` +
        `Dirección: ${dir}<br><br>` +
        `Puedes cancelar hasta ${horasCanc} h antes desde Mis citas.`,
      sinCitas: "No tienes citas próximas agendadas.",
      tusCitas: "<strong>Tus citas próximas:</strong>",
      noCancelableNota: "(ya no cancelable en línea)",
      notaPoliticaCancelacion: (h) =>
        `<br><br>Las citas con menos de ${h} h de anticipación ya no pueden cancelarse en línea.`,
      btnCancelarCita: (id, fechaCorta, hora) => `Cancelar #${id} (${fechaCorta} ${hora})`,
      cancelacionFueraPlazo: (h) =>
        `Solo es posible cancelar con al menos ${h} h de anticipación.`,
      citaCancelada: (id, srv, fechaTxt, hora) =>
        `Tu cita <strong>#${id}</strong> (${srv}, ${fechaTxt} a las ${hora}) fue cancelada correctamente.`,
      ubicacionTitulo: "Dirección",
      horarioTitulo: "Horario",
      serviciosTitulo: "Servicios",
      sinEventosDia: "No hay citas ni bloqueos para este día.",
      bloqueoEtiqueta: "Bloqueo",
      bloqueoMotivoDemo: "Bloqueo manual del dueño",
      cancelarComoDueno: "Cancelar",
      avisoNuevaCita: (id, cliente, srv, precio, fechaTxt, hora) =>
        `<strong>Nueva cita #${id}</strong><br>Cliente: ${cliente}<br>Servicio: ${srv} ($${precio} MXN)<br>Fecha: ${fechaTxt} a las ${hora}`,
      avisoCitaCancelada: (id, cliente, srv, fechaTxt, hora) =>
        `<strong>Cita cancelada #${id}</strong><br>Cliente: ${cliente}<br>Servicio: ${srv}<br>Fecha: ${fechaTxt} a las ${hora}`,
      avisoClienteCanceladaPorDueno: (id, srv, fechaTxt, hora) =>
        `Tu cita <strong>#${id}</strong> (${srv}, ${fechaTxt} a las ${hora}) fue cancelada por el negocio.<br>Motivo: Ajuste de horario en la demo.`,
      sinAvisos: "Agenda o cancela una cita en el chat para ver los avisos que recibe el dueño.",
      clienteDemo: "Visitante Demo",
      reglas: [
        "Lunes a viernes: 10:00–14:00 y 16:00–20:00; sábado: 09:00–15:00; domingo cerrado.",
        "Intervalo entre huecos: 30 min. Cada servicio debe caber completo antes del descanso o cierre.",
        "Antelación mínima para reservar: 60 min. Horizonte máximo: 14 días.",
        "Cancelación en línea permitida hasta 3 h antes de la cita."
      ]
    },
    en: {
      tituloApp: "Appointment Bot — Barbería Ejemplo",
      subtituloApp: "Interactive simulation of the Telegram booking flow and owner dashboard",
      verRepo: "View source on GitHub",
      avisoEtiqueta: "SIMULATION",
      avisoTexto:
        "This page is a client-side browser simulation running the exact same scheduling rules and sample data from negocio.ejemplo.json. The real bot runs on Telegram and requires your own token from @BotFather.",
      chatHeading: "Barbería Ejemplo · Bot",
      chatStatus: "booking bot · UTC-06:00",
      btnReiniciar: "Restart /start",
      placeholderInput: "Type /start or tap the buttons...",
      btnEnviar: "Send",
      ownerHeading: "Owner view",
      ownerSubtitle: "Daily schedule and instant Telegram alerts the owner receives",
      agendaTitulo: "Day schedule",
      btnBloquear: "Block 12:00–13:00 (this day)",
      btnLimpiarBloqueos: "Clear day blocks",
      avisosTitulo: "Owner notifications (ADMIN_CHAT_ID)",
      reglasTitulo: "Active rules (negocio.ejemplo.json)",
      footer: "Open-source portfolio project (MIT) · Python standard library only + SQLite.",
      diasCortos: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
      diasLargos: ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
      mesesCortos: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
      hoy: "Today",
      manana: "Tomorrow",
      cerrado: "Closed",
      menuAgendar: "Book appointment",
      menuMisCitas: "My appointments",
      menuUbicacion: "Location & hours",
      volverMenu: "Main menu",
      cambiarServicio: "Change service",
      cambiarDia: "Change day",
      cambiarHora: "Change time",
      confirmarCita: "Confirm booking",
      cancelar: "Cancel",
      agendarOtra: "Book another",
      bienvenida: "Hi! Welcome to <strong>Barbería Ejemplo</strong>.<br><br>Choose an option to try the bot:",
      ayudaTexto: "Use the menu buttons or type <code>/start</code> to return to the start.",
      paso1: "<strong>Step 1 of 4:</strong> Choose the service you want to book:",
      paso2: (srv) =>
        `<strong>Step 2 of 4:</strong> ${srv}<br>Choose a day with available slots:`,
      paso3: (srv, fechaTxt) =>
        `<strong>Step 3 of 4:</strong> ${srv}<br>Day: <strong>${fechaTxt}</strong><br>Choose a time:`,
      paso4: (srv, dur, fechaTxt, hora, precio, dir) =>
        `<strong>Step 4 of 4: Confirm your appointment</strong><br><br>` +
        `Service: <strong>${srv}</strong> (${dur} min)<br>` +
        `Day: <strong>${fechaTxt}</strong><br>` +
        `Time: <strong>${hora}</strong><br>` +
        `Price: <strong>$${precio} MXN</strong><br>` +
        `Location: ${dir}`,
      sinDias: "There are currently no available days for this service.",
      huecoOcupado: "That slot was just taken or is no longer available. Please pick another time.",
      citaConfirmada: (id, srv, fechaTxt, hora, precio, dir, horasCanc) =>
        `<strong>Booking confirmed (#${id})</strong><br><br>` +
        `Thanks! We look forward to seeing you at <strong>Barbería Ejemplo</strong>.<br><br>` +
        `Service: ${srv}<br>` +
        `Day: ${fechaTxt}<br>` +
        `Time: ${hora}<br>` +
        `Price: $${precio} MXN<br>` +
        `Address: ${dir}<br><br>` +
        `You can cancel up to ${horasCanc} h in advance from My appointments.`,
      sinCitas: "You have no upcoming appointments.",
      tusCitas: "<strong>Your upcoming appointments:</strong>",
      noCancelableNota: "(online cancellation closed)",
      notaPoliticaCancelacion: (h) =>
        `<br><br>Appointments within ${h} h of start time can no longer be cancelled online.`,
      btnCancelarCita: (id, fechaCorta, hora) => `Cancel #${id} (${fechaCorta} ${hora})`,
      cancelacionFueraPlazo: (h) =>
        `Appointments can only be cancelled at least ${h} h in advance.`,
      citaCancelada: (id, srv, fechaTxt, hora) =>
        `Your appointment <strong>#${id}</strong> (${srv}, ${fechaTxt} at ${hora}) has been cancelled.`,
      ubicacionTitulo: "Address",
      horarioTitulo: "Hours",
      serviciosTitulo: "Services",
      sinEventosDia: "No appointments or blocks scheduled for this day.",
      bloqueoEtiqueta: "Block",
      bloqueoMotivoDemo: "Owner manual block",
      cancelarComoDueno: "Cancel",
      avisoNuevaCita: (id, cliente, srv, precio, fechaTxt, hora) =>
        `<strong>New booking #${id}</strong><br>Client: ${cliente}<br>Service: ${srv} ($${precio} MXN)<br>Date: ${fechaTxt} at ${hora}`,
      avisoCitaCancelada: (id, cliente, srv, fechaTxt, hora) =>
        `<strong>Booking cancelled #${id}</strong><br>Client: ${cliente}<br>Service: ${srv}<br>Date: ${fechaTxt} at ${hora}`,
      avisoClienteCanceladaPorDueno: (id, srv, fechaTxt, hora) =>
        `Your appointment <strong>#${id}</strong> (${srv}, ${fechaTxt} at ${hora}) was cancelled by the shop.<br>Reason: Schedule adjustment in demo.`,
      sinAvisos: "Book or cancel an appointment in the chat to see the alerts sent to the owner.",
      clienteDemo: "Demo Visitor",
      reglas: [
        "Monday to Friday: 10:00–14:00 & 16:00–20:00; Saturday: 09:00–15:00; Sunday closed.",
        "Slot step: 30 min. Full service duration must fit before midday break or closing.",
        "Minimum lead time: 60 min. Maximum booking window: 14 days ahead.",
        "Online cancellation allowed up to 3 h before the appointment."
      ]
    }
  };

  // Utilidades de tiempo en desfase fijo UTC-06:00 (sin horario de verano)
  function obtenerAhoraNegocioMs() {
    return Date.now();
  }

  function aPartesNegocio(epochMs) {
    const desplazado = new Date(epochMs + NEGOCIO.desfase_minutos * 60000);
    return {
      anio: desplazado.getUTCFullYear(),
      mes: desplazado.getUTCMonth() + 1,
      dia: desplazado.getUTCDate(),
      hora: desplazado.getUTCHours(),
      minuto: desplazado.getUTCMinutes(),
      diaSemana: desplazado.getUTCDay()
    };
  }

  function crearEpochNegocio(fechaIso, horaMin) {
    const [anio, mes, dia] = fechaIso.split("-").map(Number);
    const [hora, minuto] = horaMin.split(":").map(Number);
    const utcMs = Date.UTC(anio, mes - 1, dia, hora, minuto, 0, 0);
    return utcMs - NEGOCIO.desfase_minutos * 60000;
  }

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function partesAFechaIso(p) {
    return `${p.anio}-${pad2(p.mes)}-${pad2(p.dia)}`;
  }

  function sumarDiasIso(fechaIso, dias) {
    const baseMs = crearEpochNegocio(fechaIso, "12:00") + dias * 86400000;
    return partesAFechaIso(aPartesNegocio(baseMs));
  }

  function escaparHtml(texto) {
    return String(texto)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function horaDesdeMs(epochMs) {
    const p = aPartesNegocio(epochMs);
    return `${pad2(p.hora)}:${pad2(p.minuto)}`;
  }

  function parsearMinutosDia(hhmm) {
    const [h, m] = hhmm.split(":").map(Number);
    return h * 60 + m;
  }

  function minutosAHhmm(totalMin) {
    return `${pad2(Math.floor(totalMin / 60))}:${pad2(totalMin % 60)}`;
  }

  function seSolapan(iniA, finA, iniB, finB) {
    return iniA < finB && finA > iniB;
  }

  // Misma lógica pura de huecos que citas/agenda.py
  function calcularHuecosLibres(servicio, fechaIso, ahoraMs) {
    const hoyIso = partesAFechaIso(aPartesNegocio(ahoraMs));
    const maxIso = sumarDiasIso(hoyIso, NEGOCIO.dias_maximos_adelante);
    if (fechaIso < hoyIso || fechaIso > maxIso) return [];
    if (NEGOCIO.festivos.includes(fechaIso)) return [];

    const diaSemana = aPartesNegocio(crearEpochNegocio(fechaIso, "12:00")).diaSemana;
    const tramos = NEGOCIO.horario[CLAVES_DIA[diaSemana]] || [];
    if (tramos.length === 0) return [];

    const limiteAntelacionMs = ahoraMs + NEGOCIO.antelacion_minima_min * 60000;
    const duracionMs = servicio.duracion_min * 60000;

    const ocupados = [];
    for (const cita of estado.citas) {
      if (cita.estado === "confirmada") {
        ocupados.push([cita.inicioMs, cita.finMs]);
      }
    }
    for (const bloqueo of estado.bloqueos) {
      ocupados.push([bloqueo.inicioMs, bloqueo.finMs]);
    }

    const huecos = [];
    for (const tramo of tramos) {
      let cursorMin = parsearMinutosDia(tramo.inicio);
      const finMin = parsearMinutosDia(tramo.fin);
      while (cursorMin + servicio.duracion_min <= finMin) {
        const hhmm = minutosAHhmm(cursorMin);
        const iniMs = crearEpochNegocio(fechaIso, hhmm);
        const finMs = iniMs + duracionMs;
        if (iniMs >= limiteAntelacionMs) {
          const choca = ocupados.some(([oIni, oFin]) => seSolapan(iniMs, finMs, oIni, oFin));
          if (!choca) {
            huecos.push({ inicioMs: iniMs, finMs, hora: hhmm });
          }
        }
        cursorMin += NEGOCIO.intervalo_huecos_min;
      }
    }
    return huecos;
  }

  function diasConHuecos(servicio, ahoraMs) {
    const hoyIso = partesAFechaIso(aPartesNegocio(ahoraMs));
    const fechas = [];
    for (let i = 0; i <= NEGOCIO.dias_maximos_adelante; i += 1) {
      const fechaIso = sumarDiasIso(hoyIso, i);
      if (calcularHuecosLibres(servicio, fechaIso, ahoraMs).length > 0) {
        fechas.push(fechaIso);
      }
    }
    return fechas;
  }

  function puedeCancelarCliente(cita, ahoraMs) {
    if (cita.estado !== "confirmada") return false;
    return cita.inicioMs - ahoraMs >= NEGOCIO.horas_minimas_cancelacion * 3600000;
  }

  // Estado de la simulación
  const estado = {
    idioma: "es",
    siguienteCitaId: 101,
    siguienteBloqueoId: 1,
    citas: [],
    bloqueos: [],
    avisos: [],
    diaSeleccionadoOwner: ""
  };

  function nombreServicio(srv) {
    return estado.idioma === "en" ? srv.nombreEn : srv.nombre;
  }

  function obtenerServicio(id) {
    return NEGOCIO.servicios.find((s) => s.id === id) || null;
  }

  function formatearFechaCorta(fechaIso) {
    const t = I18N[estado.idioma];
    const p = aPartesNegocio(crearEpochNegocio(fechaIso, "12:00"));
    return `${t.diasCortos[p.diaSemana]} ${p.dia} ${t.mesesCortos[p.mes - 1]}`;
  }

  function formatearFechaLarga(fechaIso) {
    const t = I18N[estado.idioma];
    const p = aPartesNegocio(crearEpochNegocio(fechaIso, "12:00"));
    return `${t.diasLargos[p.diaSemana]} ${p.dia} ${t.mesesCortos[p.mes - 1]} ${p.anio}`;
  }

  function inicializarDatosEjemplo() {
    const ahoraMs = obtenerAhoraNegocioMs();
    const hoyIso = partesAFechaIso(aPartesNegocio(ahoraMs));

    // Busca el primer día abierto con huecos para poblar una cita de ejemplo de otro cliente.
    const srvCorte = obtenerServicio("corte");
    const fechasAbiertas = diasConHuecos(srvCorte, ahoraMs);
    const diaEjemplo = fechasAbiertas[0] || sumarDiasIso(hoyIso, 1);
    estado.diaSeleccionadoOwner = diaEjemplo;

    const huecosEjemplo = calcularHuecosLibres(srvCorte, diaEjemplo, ahoraMs);
    if (huecosEjemplo.length >= 2) {
      const h = huecosEjemplo[1];
      estado.citas.push({
        id: estado.siguienteCitaId++,
        esDelUsuario: false,
        clienteNombre: "Carlos M.",
        servicioId: srvCorte.id,
        inicioMs: h.inicioMs,
        finMs: h.finMs,
        fechaIso: diaEjemplo,
        hora: h.hora,
        precioMxn: srvCorte.precio_mxn,
        estado: "confirmada"
      });
    }
  }

  // Referencias DOM
  const els = {
    tituloApp: document.getElementById("titulo-app"),
    subtituloApp: document.getElementById("subtitulo-app"),
    linkRepo: document.getElementById("link-repo"),
    avisoEtiqueta: document.getElementById("aviso-etiqueta"),
    avisoTexto: document.getElementById("aviso-texto"),
    chatHeading: document.getElementById("chat-heading"),
    chatStatus: document.getElementById("chat-status"),
    btnReiniciar: document.getElementById("btn-reiniciar"),
    chatMensajes: document.getElementById("chat-mensajes"),
    chatForm: document.getElementById("chat-form"),
    chatInput: document.getElementById("chat-input"),
    btnEnviar: document.getElementById("btn-enviar"),
    ownerHeading: document.getElementById("owner-heading"),
    ownerSubtitle: document.getElementById("owner-subtitle"),
    relojSimulado: document.getElementById("reloj-simulado"),
    agendaTitulo: document.getElementById("agenda-titulo"),
    selectorDia: document.getElementById("selector-dia"),
    ownerAgenda: document.getElementById("owner-agenda"),
    btnBloquearEjemplo: document.getElementById("btn-bloquear-ejemplo"),
    btnLimpiarBloqueos: document.getElementById("btn-limpiar-bloqueos"),
    avisosTitulo: document.getElementById("avisos-titulo"),
    contadorAvisos: document.getElementById("contador-avisos"),
    ownerAvisos: document.getElementById("owner-avisos"),
    reglasTitulo: document.getElementById("reglas-titulo"),
    reglasLista: document.getElementById("reglas-lista"),
    footerTexto: document.getElementById("footer-texto"),
    btnLangEs: document.getElementById("btn-lang-es"),
    btnLangEn: document.getElementById("btn-lang-en")
  };

  function agregarMensajeChat(tipo, htmlContenido, teclado = null) {
    const wrap = document.createElement("div");
    wrap.className = `msg-wrap ${tipo}`;

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    bubble.innerHTML = htmlContenido;

    const hora = document.createElement("span");
    hora.className = "msg-time";
    hora.textContent = horaDesdeMs(obtenerAhoraNegocioMs());
    bubble.appendChild(hora);
    wrap.appendChild(bubble);

    if (teclado && teclado.length > 0) {
      const kb = document.createElement("div");
      kb.className = "inline-kb";
      for (const fila of teclado) {
        const rowEl = document.createElement("div");
        rowEl.className = "inline-kb-row";
        for (const btn of fila) {
          const b = document.createElement("button");
          b.type = "button";
          b.className = `inline-btn ${btn.estilo || ""}`.trim();
          b.textContent = btn.texto;
          b.addEventListener("click", () => {
            desactivarTecladosAnteriores();
            manejarAccion(btn.accion, btn.texto);
          });
          rowEl.appendChild(b);
        }
        kb.appendChild(rowEl);
      }
      wrap.appendChild(kb);
    }

    els.chatMensajes.appendChild(wrap);
    els.chatMensajes.scrollTop = els.chatMensajes.scrollHeight;
  }

  function desactivarTecladosAnteriores() {
    const botones = els.chatMensajes.querySelectorAll(".inline-btn");
    for (const b of botones) {
      b.disabled = true;
    }
  }

  function botonesMenuPrincipal() {
    const t = I18N[estado.idioma];
    return [
      [{ texto: t.menuAgendar, accion: "m:ag" }],
      [{ texto: t.menuMisCitas, accion: "m:mc" }],
      [{ texto: t.menuUbicacion, accion: "m:ub" }]
    ];
  }

  function agrupar(lista, tam) {
    const filas = [];
    for (let i = 0; i < lista.length; i += tam) {
      filas.push(lista.slice(i, i + tam));
    }
    return filas;
  }

  function mostrarMenuPrincipal() {
    const t = I18N[estado.idioma];
    agregarMensajeChat("bot", t.bienvenida, botonesMenuPrincipal());
  }

  function mostrarServicios() {
    const t = I18N[estado.idioma];
    const filas = NEGOCIO.servicios.map((s) => [
      {
        texto: `${nombreServicio(s)} (${s.duracion_min} min · $${s.precio_mxn} MXN)`,
        accion: `s:${s.id}`
      }
    ]);
    filas.push([{ texto: t.volverMenu, accion: "m:in" }]);
    agregarMensajeChat("bot", t.paso1, filas);
  }

  function mostrarDias(servicioId) {
    const t = I18N[estado.idioma];
    const srv = obtenerServicio(servicioId);
    if (!srv) {
      mostrarMenuPrincipal();
      return;
    }
    const fechas = diasConHuecos(srv, obtenerAhoraNegocioMs());
    if (fechas.length === 0) {
      agregarMensajeChat("bot", t.sinDias, [
        [{ texto: t.cambiarServicio, accion: "m:ag" }],
        [{ texto: t.volverMenu, accion: "m:in" }]
      ]);
      return;
    }
    const botones = fechas.map((f) => ({
      texto: formatearFechaCorta(f),
      accion: `d:${srv.id}:${f}`
    }));
    const teclado = agrupar(botones, 2);
    teclado.push([
      { texto: t.cambiarServicio, accion: "m:ag" },
      { texto: t.volverMenu, accion: "m:in" }
    ]);
    agregarMensajeChat(
      "bot",
      t.paso2(`${escaparHtml(nombreServicio(srv))} (${srv.duracion_min} min · $${srv.precio_mxn} MXN)`),
      teclado
    );
  }

  function mostrarHoras(servicioId, fechaIso) {
    const t = I18N[estado.idioma];
    const srv = obtenerServicio(servicioId);
    if (!srv) {
      mostrarMenuPrincipal();
      return;
    }
    const huecos = calcularHuecosLibres(srv, fechaIso, obtenerAhoraNegocioMs());
    if (huecos.length === 0) {
      agregarMensajeChat("bot", t.huecoOcupado, [
        [{ texto: t.cambiarDia, accion: `s:${srv.id}` }],
        [{ texto: t.volverMenu, accion: "m:in" }]
      ]);
      return;
    }
    const botones = huecos.map((h) => ({
      texto: h.hora,
      accion: `h:${srv.id}:${fechaIso}:${h.hora}`
    }));
    const teclado = agrupar(botones, 3);
    teclado.push([
      { texto: t.cambiarDia, accion: `s:${srv.id}` },
      { texto: t.volverMenu, accion: "m:in" }
    ]);
    agregarMensajeChat(
      "bot",
      t.paso3(escaparHtml(nombreServicio(srv)), formatearFechaLarga(fechaIso)),
      teclado
    );
  }

  function mostrarConfirmacion(servicioId, fechaIso, hora) {
    const t = I18N[estado.idioma];
    const srv = obtenerServicio(servicioId);
    if (!srv) {
      mostrarMenuPrincipal();
      return;
    }
    const huecos = calcularHuecosLibres(srv, fechaIso, obtenerAhoraNegocioMs());
    if (!huecos.some((h) => h.hora === hora)) {
      agregarMensajeChat("bot", t.huecoOcupado, [
        [{ texto: t.cambiarHora, accion: `d:${srv.id}:${fechaIso}` }],
        [{ texto: t.volverMenu, accion: "m:in" }]
      ]);
      return;
    }
    const html = t.paso4(
      escaparHtml(nombreServicio(srv)),
      srv.duracion_min,
      formatearFechaLarga(fechaIso),
      escaparHtml(hora),
      srv.precio_mxn,
      escaparHtml(NEGOCIO.direccion)
    );
    agregarMensajeChat("bot", html, [
      [{ texto: t.confirmarCita, accion: `c:${srv.id}:${fechaIso}:${hora}`, estilo: "confirm" }],
      [
        { texto: t.cambiarHora, accion: `d:${srv.id}:${fechaIso}` },
        { texto: t.cancelar, accion: "m:in" }
      ]
    ]);
  }

  function confirmarCita(servicioId, fechaIso, hora) {
    const t = I18N[estado.idioma];
    const srv = obtenerServicio(servicioId);
    const ahoraMs = obtenerAhoraNegocioMs();
    if (!srv) {
      mostrarMenuPrincipal();
      return;
    }
    const huecos = calcularHuecosLibres(srv, fechaIso, ahoraMs);
    const hueco = huecos.find((h) => h.hora === hora);
    if (!hueco) {
      agregarMensajeChat("bot", t.huecoOcupado, [
        [{ texto: t.cambiarHora, accion: `d:${srv.id}:${fechaIso}` }],
        [{ texto: t.volverMenu, accion: "m:in" }]
      ]);
      return;
    }

    const cita = {
      id: estado.siguienteCitaId++,
      esDelUsuario: true,
      clienteNombre: t.clienteDemo,
      servicioId: srv.id,
      inicioMs: hueco.inicioMs,
      finMs: hueco.finMs,
      fechaIso,
      hora,
      precioMxn: srv.precio_mxn,
      estado: "confirmada"
    };
    estado.citas.push(cita);

    agregarMensajeChat(
      "bot",
      t.citaConfirmada(
        cita.id,
        escaparHtml(nombreServicio(srv)),
        formatearFechaLarga(fechaIso),
        hora,
        srv.precio_mxn,
        escaparHtml(NEGOCIO.direccion),
        NEGOCIO.horas_minimas_cancelacion
      ),
      [
        [{ texto: t.menuMisCitas, accion: "m:mc" }],
        [{ texto: t.volverMenu, accion: "m:in" }]
      ]
    );

    registrarAvisoDueno(
      "nueva",
      t.avisoNuevaCita(
        cita.id,
        escaparHtml(cita.clienteNombre),
        escaparHtml(nombreServicio(srv)),
        srv.precio_mxn,
        formatearFechaLarga(fechaIso),
        hora
      )
    );
    estado.diaSeleccionadoOwner = fechaIso;
    renderPanelDueno();
  }

  function mostrarMisCitas() {
    const t = I18N[estado.idioma];
    const ahoraMs = obtenerAhoraNegocioMs();
    const mias = estado.citas
      .filter((c) => c.esDelUsuario && c.estado === "confirmada" && c.inicioMs >= ahoraMs)
      .sort((a, b) => a.inicioMs - b.inicioMs);

    if (mias.length === 0) {
      agregarMensajeChat("bot", t.sinCitas, [
        [{ texto: t.menuAgendar, accion: "m:ag" }],
        [{ texto: t.volverMenu, accion: "m:in" }]
      ]);
      return;
    }

    const lineas = [t.tusCitas, ""];
    const teclado = [];
    let hayNoCancelable = false;

    for (const c of mias) {
      const srv = obtenerServicio(c.servicioId);
      const srvNombre = srv ? nombreServicio(srv) : c.servicioId;
      const cancelable = puedeCancelarCliente(c, ahoraMs);
      const nota = cancelable ? "" : ` <em>${t.noCancelableNota}</em>`;
      lineas.push(
        `• <strong>#${c.id}</strong> ${escaparHtml(srvNombre)} — ${formatearFechaCorta(c.fechaIso)} ${c.hora} ($${c.precioMxn} MXN)${nota}`
      );
      if (cancelable) {
        teclado.push([
          {
            texto: t.btnCancelarCita(c.id, formatearFechaCorta(c.fechaIso), c.hora),
            accion: `x:${c.id}`,
            estilo: "danger"
          }
        ]);
      } else {
        hayNoCancelable = true;
      }
    }

    let html = lineas.join("<br>");
    if (hayNoCancelable) {
      html += t.notaPoliticaCancelacion(NEGOCIO.horas_minimas_cancelacion);
    }

    teclado.push([
      { texto: t.agendarOtra, accion: "m:ag" },
      { texto: t.volverMenu, accion: "m:in" }
    ]);
    agregarMensajeChat("bot", html, teclado);
  }

  function cancelarCitaCliente(citaIdStr) {
    const t = I18N[estado.idioma];
    const citaId = Number(citaIdStr);
    const cita = estado.citas.find((c) => c.id === citaId && c.esDelUsuario);
    if (!cita || cita.estado !== "confirmada") {
      mostrarMisCitas();
      return;
    }
    const ahoraMs = obtenerAhoraNegocioMs();
    if (!puedeCancelarCliente(cita, ahoraMs)) {
      agregarMensajeChat(
        "bot",
        t.cancelacionFueraPlazo(NEGOCIO.horas_minimas_cancelacion),
        [[{ texto: t.menuMisCitas, accion: "m:mc" }, { texto: t.volverMenu, accion: "m:in" }]]
      );
      return;
    }

    cita.estado = "cancelada";
    const srv = obtenerServicio(cita.servicioId);
    const srvNombre = srv ? nombreServicio(srv) : cita.servicioId;

    agregarMensajeChat(
      "bot",
      t.citaCancelada(cita.id, escaparHtml(srvNombre), formatearFechaLarga(cita.fechaIso), cita.hora),
      [
        [{ texto: t.agendarOtra, accion: "m:ag" }],
        [{ texto: t.volverMenu, accion: "m:in" }]
      ]
    );

    registrarAvisoDueno(
      "cancelada",
      t.avisoCitaCancelada(
        cita.id,
        escaparHtml(cita.clienteNombre),
        escaparHtml(srvNombre),
        formatearFechaLarga(cita.fechaIso),
        cita.hora
      )
    );
    renderPanelDueno();
  }

  function mostrarUbicacion() {
    const t = I18N[estado.idioma];
    const ordenDias = [1, 2, 3, 4, 5, 6, 0]; // Lunes a domingo
    const horarioLineas = ordenDias.map((idx) => {
      const tramos = NEGOCIO.horario[CLAVES_DIA[idx]];
      const nombreDia = t.diasLargos[idx];
      if (!tramos || tramos.length === 0) {
        return `• ${nombreDia}: ${t.cerrado}`;
      }
      const txt = tramos.map((tr) => `${tr.inicio}–${tr.fin}`).join(" / ");
      return `• ${nombreDia}: ${txt}`;
    });

    const serviciosLineas = NEGOCIO.servicios.map(
      (s) => `• ${escaparHtml(nombreServicio(s))} (${s.duracion_min} min) — $${s.precio_mxn} MXN`
    );

    const html =
      `<strong>${escaparHtml(NEGOCIO.nombre)}</strong><br><br>` +
      `<strong>${t.ubicacionTitulo}:</strong> ${escaparHtml(NEGOCIO.direccion)}<br><br>` +
      `<strong>${t.horarioTitulo}:</strong><br>${horarioLineas.join("<br>")}<br><br>` +
      `<strong>${t.serviciosTitulo}:</strong><br>${serviciosLineas.join("<br>")}`;

    agregarMensajeChat("bot", html, [
      [{ texto: t.menuAgendar, accion: "m:ag" }],
      [{ texto: t.volverMenu, accion: "m:in" }]
    ]);
  }

  function manejarAccion(accion, etiquetaUsuario) {
    if (etiquetaUsuario) {
      agregarMensajeChat("user", escaparHtml(etiquetaUsuario));
    }

    const partes = accion.split(":");
    const tipo = partes[0];

    if (tipo === "m") {
      if (partes[1] === "in") mostrarMenuPrincipal();
      else if (partes[1] === "ag") mostrarServicios();
      else if (partes[1] === "mc") mostrarMisCitas();
      else if (partes[1] === "ub") mostrarUbicacion();
    } else if (tipo === "s") {
      mostrarDias(partes[1]);
    } else if (tipo === "d") {
      mostrarHoras(partes[1], partes[2]);
    } else if (tipo === "h") {
      mostrarConfirmacion(partes[1], partes[2], `${partes[3]}:${partes[4]}`);
    } else if (tipo === "c") {
      confirmarCita(partes[1], partes[2], `${partes[3]}:${partes[4]}`);
    } else if (tipo === "x") {
      cancelarCitaCliente(partes[1]);
    }
  }

  function registrarAvisoDueno(tipo, htmlContenido) {
    estado.avisos.unshift({
      tipo,
      html: htmlContenido,
      hora: horaDesdeMs(obtenerAhoraNegocioMs())
    });
  }

  function poblarSelectorDias() {
    const t = I18N[estado.idioma];
    const ahoraMs = obtenerAhoraNegocioMs();
    const hoyIso = partesAFechaIso(aPartesNegocio(ahoraMs));
    const mananaIso = sumarDiasIso(hoyIso, 1);

    els.selectorDia.innerHTML = "";
    for (let i = 0; i <= NEGOCIO.dias_maximos_adelante; i += 1) {
      const f = sumarDiasIso(hoyIso, i);
      const opt = document.createElement("option");
      opt.value = f;
      let sufijo = "";
      if (f === hoyIso) sufijo = ` (${t.hoy})`;
      else if (f === mananaIso) sufijo = ` (${t.manana})`;
      opt.textContent = `${formatearFechaCorta(f)}${sufijo}`;
      els.selectorDia.appendChild(opt);
    }

    if (
      estado.diaSeleccionadoOwner &&
      Array.from(els.selectorDia.options).some((o) => o.value === estado.diaSeleccionadoOwner)
    ) {
      els.selectorDia.value = estado.diaSeleccionadoOwner;
    } else {
      estado.diaSeleccionadoOwner = els.selectorDia.value;
    }
  }

  function renderPanelDueno() {
    const t = I18N[estado.idioma];
    const ahoraMs = obtenerAhoraNegocioMs();
    const p = aPartesNegocio(ahoraMs);
    els.relojSimulado.textContent = `${pad2(p.hora)}:${pad2(p.minuto)} UTC-06:00`;

    poblarSelectorDias();
    const dia = estado.diaSeleccionadoOwner;

    const citasDia = estado.citas
      .filter((c) => c.fechaIso === dia)
      .sort((a, b) => a.inicioMs - b.inicioMs);
    const bloqueosDia = estado.bloqueos
      .filter((b) => b.fechaIso === dia)
      .sort((a, b) => a.inicioMs - b.inicioMs);

    els.ownerAgenda.innerHTML = "";

    if (citasDia.length === 0 && bloqueosDia.length === 0) {
      const vacio = document.createElement("p");
      vacio.className = "agenda-empty";
      vacio.textContent = t.sinEventosDia;
      els.ownerAgenda.appendChild(vacio);
    } else {
      for (const c of citasDia) {
        const srv = obtenerServicio(c.servicioId);
        const srvNombre = srv ? nombreServicio(srv) : c.servicioId;
        const item = document.createElement("div");
        item.className = `agenda-item ${c.estado === "cancelada" ? "cancelada" : ""}`.trim();

        const info = document.createElement("div");
        const finHora = horaDesdeMs(c.finMs);
        info.innerHTML =
          `<span class="agenda-hora">${c.hora}–${finHora}</span> · #${c.id} ${escaparHtml(srvNombre)}<br>` +
          `<small>${escaparHtml(c.clienteNombre)} · $${c.precioMxn} MXN</small>`;
        item.appendChild(info);

        if (c.estado === "confirmada") {
          const btnCanc = document.createElement("button");
          btnCanc.type = "button";
          btnCanc.className = "btn-cancel-owner";
          btnCanc.textContent = t.cancelarComoDueno;
          btnCanc.addEventListener("click", () => {
            c.estado = "cancelada";
            if (c.esDelUsuario) {
              agregarMensajeChat(
                "bot",
                t.avisoClienteCanceladaPorDueno(
                  c.id,
                  escaparHtml(srvNombre),
                  formatearFechaLarga(c.fechaIso),
                  c.hora
                ),
                [[{ texto: t.agendarOtra, accion: "m:ag" }]]
              );
            }
            renderPanelDueno();
          });
          item.appendChild(btnCanc);
        }

        els.ownerAgenda.appendChild(item);
      }

      for (const b of bloqueosDia) {
        const item = document.createElement("div");
        item.className = "agenda-item bloqueo";
        const info = document.createElement("div");
        info.innerHTML =
          `<span class="agenda-hora">${b.inicio}–${b.fin}</span> · ${t.bloqueoEtiqueta} #${b.id}<br>` +
          `<small>${escaparHtml(b.motivo)}</small>`;
        item.appendChild(info);
        els.ownerAgenda.appendChild(item);
      }
    }

    els.contadorAvisos.textContent = String(estado.avisos.length);
    els.ownerAvisos.innerHTML = "";
    if (estado.avisos.length === 0) {
      const pVacio = document.createElement("p");
      pVacio.className = "agenda-empty";
      pVacio.textContent = t.sinAvisos;
      els.ownerAvisos.appendChild(pVacio);
    } else {
      for (const aviso of estado.avisos.slice(0, 8)) {
        const card = document.createElement("div");
        card.className = `aviso-card ${aviso.tipo}`;
        card.innerHTML = `${aviso.html}<div class="aviso-meta">${aviso.hora} · Telegram</div>`;
        els.ownerAvisos.appendChild(card);
      }
    }
  }

  function aplicarIdioma(nuevoIdioma) {
    estado.idioma = nuevoIdioma;
    document.documentElement.lang = nuevoIdioma;
    const t = I18N[nuevoIdioma];

    els.tituloApp.textContent = t.tituloApp;
    els.subtituloApp.textContent = t.subtituloApp;
    els.linkRepo.textContent = t.verRepo;
    els.avisoEtiqueta.textContent = t.avisoEtiqueta;
    els.avisoTexto.textContent = t.avisoTexto;
    els.chatHeading.textContent = t.chatHeading;
    els.chatStatus.textContent = t.chatStatus;
    els.btnReiniciar.textContent = t.btnReiniciar;
    els.chatInput.placeholder = t.placeholderInput;
    els.btnEnviar.textContent = t.btnEnviar;
    els.ownerHeading.textContent = t.ownerHeading;
    els.ownerSubtitle.textContent = t.ownerSubtitle;
    els.agendaTitulo.textContent = t.agendaTitulo;
    els.btnBloquearEjemplo.textContent = t.btnBloquear;
    els.btnLimpiarBloqueos.textContent = t.btnLimpiarBloqueos;
    els.avisosTitulo.textContent = t.avisosTitulo;
    els.reglasTitulo.textContent = t.reglasTitulo;
    els.footerTexto.textContent = t.footer;

    els.reglasLista.innerHTML = "";
    for (const regla of t.reglas) {
      const li = document.createElement("li");
      li.textContent = regla;
      els.reglasLista.appendChild(li);
    }

    els.btnLangEs.classList.toggle("active", nuevoIdioma === "es");
    els.btnLangEs.setAttribute("aria-pressed", String(nuevoIdioma === "es"));
    els.btnLangEn.classList.toggle("active", nuevoIdioma === "en");
    els.btnLangEn.setAttribute("aria-pressed", String(nuevoIdioma === "en"));

    renderPanelDueno();
    reiniciarChat();
  }

  function reiniciarChat() {
    els.chatMensajes.innerHTML = "";
    agregarMensajeChat("user", "/start");
    mostrarMenuPrincipal();
  }

  // Eventos UI
  els.btnLangEs.addEventListener("click", () => {
    if (estado.idioma !== "es") aplicarIdioma("es");
  });

  els.btnLangEn.addEventListener("click", () => {
    if (estado.idioma !== "en") aplicarIdioma("en");
  });

  els.btnReiniciar.addEventListener("click", () => {
    reiniciarChat();
  });

  els.chatForm.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const texto = els.chatInput.value.trim();
    if (!texto) return;
    els.chatInput.value = "";
    desactivarTecladosAnteriores();
    agregarMensajeChat("user", escaparHtml(texto));

    if (texto.toLowerCase().startsWith("/start")) {
      mostrarMenuPrincipal();
    } else {
      const t = I18N[estado.idioma];
      agregarMensajeChat("bot", t.ayudaTexto, botonesMenuPrincipal());
    }
  });

  els.selectorDia.addEventListener("change", () => {
    estado.diaSeleccionadoOwner = els.selectorDia.value;
    renderPanelDueno();
  });

  els.btnBloquearEjemplo.addEventListener("click", () => {
    const t = I18N[estado.idioma];
    const dia = estado.diaSeleccionadoOwner;
    if (!dia) return;
    const iniMs = crearEpochNegocio(dia, "12:00");
    const finMs = crearEpochNegocio(dia, "13:00");
    const yaExiste = estado.bloqueos.some((b) => b.fechaIso === dia && b.inicio === "12:00");
    if (!yaExiste) {
      estado.bloqueos.push({
        id: estado.siguienteBloqueoId++,
        fechaIso: dia,
        inicio: "12:00",
        fin: "13:00",
        inicioMs: iniMs,
        finMs,
        motivo: t.bloqueoMotivoDemo
      });
      renderPanelDueno();
    }
  });

  els.btnLimpiarBloqueos.addEventListener("click", () => {
    const dia = estado.diaSeleccionadoOwner;
    estado.bloqueos = estado.bloqueos.filter((b) => b.fechaIso !== dia);
    renderPanelDueno();
  });

  // Arranque
  inicializarDatosEjemplo();
  aplicarIdioma("es");
})();

// Crédito de autoría en la consola.
console.info('bot-citas-negocio · © 2026 Gaap72 · https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938');
