"""Interface language: Portuguese source strings are the keys, ``EN`` holds their English text."""
import os

LANGS = {"pt": "Português (Brasil)", "en": "English"}
LANG = "pt"                       # set at startup by the app (settings, else the system language)


def system_lang(env=os.environ):
    """"pt" when the first non-empty of LANGUAGE/LC_ALL/LC_MESSAGES/LANG is Portuguese, else "en"."""
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = env.get(var, "").split(":")[0]
        if value:
            return "pt" if value.lower().startswith("pt") else "en"
    return "en"


def _(text):
    return EN.get(text, text) if LANG == "en" else text


EN = {
    "Editar o perfil ativo": "Edit the active profile",
    "Recarregar": "Reload",
    "Restaurar backup": "Restore backup",
    "Backup": "Backup",
    "‹  Início": "‹  Home",
    "Perfil {}": "Profile {}",
    "Botão {}": "Button {}",
    "função atual: {}": "current function: {}",
    "Padrões restaurados.": "Defaults restored.",
    "Este perfil está vazio: os valores são os padrões do app. Ele é criado assim que você mudar algo.": "This profile is empty: the values are the app defaults. It is created as soon as you change something.",
    "LED {} (personalizado)": "LED {} (custom)",
    "Editando: {}": "Editing: {}",
    "Opções": "Options",
    "Trocar LT/RT": "Swap LT/RT",
    "Motores": "Motors",
    "Motor esquerdo": "Left motor",
    "Motor direito": "Right motor",
    "Vibração nos gatilhos": "Trigger rumble",
    "Ativar": "Enable",
    "LT início": "LT start",
    "LT fim": "LT end",
    "RT início": "RT start",
    "RT fim": "RT end",
    "Giroscópio (6 eixos)": "Gyroscope (6-axis)",
    "Ativação": "Activation",
    "Ajustes": "Tuning",
    "Sensibilidade": "Sensitivity",
    "Compensação de zona morta": "Dead zone compensation",
    "Tema ativo no controle": "Theme active on the controller",
    "Cor": "Color",
    "Velocidade da roda": "Wheel speed",
    "Perfil selecionado": "Selected profile",
    "Perfil custom ativo neste slot": "Custom profile enabled in this slot",
    "Controle": "Controller",
    "Idioma da interface": "Interface language",
    "no perfil padrão (sem perfil custom)": "on the default profile (no custom profile)",
    "Analógico esquerdo": "Left stick",
    "Analógico direito": "Right stick",
    "Zona morta interna": "Inner dead zone",
    "Alcance externo": "Outer range",
    "Inverter eixo X esquerdo": "Invert left X axis",
    "Inverter eixo Y esquerdo": "Invert left Y axis",
    "Inverter eixo X direito": "Invert right X axis",
    "Inverter eixo Y direito": "Invert right Y axis",
    "Trocar analógicos esquerdo/direito": "Swap left/right sticks",
    "Trocar analógico esquerdo com D-pad": "Swap left stick with D-pad",
    "Gatilho LT": "LT trigger",
    "Gatilho RT": "RT trigger",
    "Início (zona morta)": "Start (dead zone)",
    "Fim (pressão total)": "End (full press)",
    "Restaurar todos os botões": "Reset all buttons",
    "Apertar vários ao mesmo tempo": "Press several at once",
    "Desligado": "Off",
    "→ Analógico direito": "→ Right stick",
    "→ Analógico esquerdo": "→ Left stick",
    "Segurar o botão": "Hold the button",
    "Apertar liga/desliga": "Press to toggle",
    "Restaurar padrões deste perfil": "Restore this profile's defaults",
    "no Perfil {}": "on Profile {}",
    "Aperte os botões do controle: eles acendem aqui.": "Press the controller's buttons: they light up here.",
    "Clique num botão do controle para escolher a função dele.\nL4/R4: botões extras do ombro · PL/PR: botões traseiros · ★: estrela/turbo.":
        "Click a button on the controller to choose its function.\nL4/R4: extra shoulder buttons · PL/PR: back buttons · ★: star/turbo.",
    "Botão de ativação": "Activation button",
    "Prévia ao vivo dos anéis de LED.\nClique num LED do desenho para pintar só ele.": "Live preview of the LED rings.\nClick an LED in the drawing to paint only that one.",
    "Nome": "Name",
    "O controle está {}. As mudanças do Perfil {} são salvas, mas só aparecem quando você ativa esse perfil no botão de perfil do controle.": "The controller is {}. Changes to Profile {} are saved, but only take effect once you activate that profile with the controller's profile button.",
    "Perfil ativo no controle: {}": "Profile active on the controller: {}",
    "padrão": "default",
    "Alterações pendentes…": "Pending changes…",
    "Salvando no controle…": "Saving to the controller…",
    "Aplicando tema de LED…": "Applying LED theme…",
    "Lendo do controle…": "Reading from the controller…",
    "Restaurando…": "Restoring…",
    "Configuração lida do controle. As mudanças são salvas automaticamente.": "Configuration read from the controller. Changes are saved automatically.",
    "Fazendo backup…": "Backing up…",
    "Erro": "Error",
    "Restaurar": "Restore",
    "Substituir toda a configuração do controle por este backup?": "Replace the controller's whole configuration with this backup?",
    "Backup restaurado e verificado.": "Backup restored and verified.",
    "verificação falhou: o controle não guardou o que foi enviado": "verification failed: the controller did not keep what was sent",
    "verificação falhou": "verification failed",
    "✓ Salvo no controle ({} bytes).": "✓ Saved to the controller ({} bytes).",
    "✓ Tema de LED aplicado: {}.": "✓ LED theme applied: {}.",
    "Arquivo inválido ({} bytes, esperado {}).": "Invalid file ({} bytes, expected {}).",
    "Dispositivo: {}\nModo: {}\nEdição: {} ({})": "Device: {}\nMode: {}\nEdition: {} ({})",
    "Backup salvo em {}": "Backup saved to {}",
    "Recentes": "Recent",
    "Botões": "Buttons",
    "Analógicos": "Sticks",
    "Gatilhos": "Triggers",
    "Vibração": "Rumble",
    "Giroscópio": "Gyroscope",
    "Perfil": "Profile",
    "Dinâmico": "Dynamic",
    "Roda": "Wheel",
    "Personalizado": "Custom",
    "Preto": "Black",
    "Linhas": "Outline",
    "Cor do desenho": "Drawing color",
    "Automática (pela edição)": "Automatic (from the edition)",
    "Rosa": "Pink",
    "Dinâmico · cor": "Dynamic · color",
    "Dinâmico · fundo": "Dynamic · background",
    "Roda · cor": "Wheel · color",
    "Roda · fundo": "Wheel · background",
    "Personalizado · todos": "Custom · all",
    "Botões ABXY": "ABXY buttons",
    "Traseiros PL / PR": "Back buttons PL / PR",
    "Controle desligado ou fora de alcance. Ligue-o: ele será lido automaticamente.":
        "Controller off or out of range. Turn it on: it will be read automatically.",
    "O modo DInput sem fio permite testar os botões e analógicos, mas não permite ler nem gravar a configuração.":
        "Wireless DInput lets you test buttons and sticks, but cannot read or write the configuration.",
    "DInput sem fio: apenas teste de entradas.": "Wireless DInput: input preview only.",
    "Para editar as configurações, volte ao XInput: desligue o controle e ligue-o só com Home, sem "
    "segurar A, B, X ou Y. Ou conecte o cabo USB.":
        "To edit settings, return to XInput: turn the controller off and back on with Home alone, "
        "without holding A, B, X or Y. Or connect the USB cable.",
    "Não é possível selecionar um perfil no DInput sem fio.": "Profile selection is unavailable in wireless DInput.",
    "Não é possível editar as configurações no DInput sem fio.": "Settings cannot be edited in wireless DInput.",
    "Não é possível ler nem restaurar backups no DInput sem fio.": "Wireless DInput cannot back up or restore settings.",
    "Teste os botões e analógicos aqui.": "Test buttons and sticks here.",
    "Clique num botão do controle para escolher a função dele.\nP1/P2: botões traseiros · ★: estrela/turbo.":
        "Click a button on the controller to choose its function.\nP1/P2: back buttons · ★: star/turbo.",
    "Traseiros P1 / P2": "Back buttons P1 / P2",
    "Atenção: o controle está conectado pelo Bluetooth, mas você está editando a configuração do modo X (receptor). "
    "O Bluetooth usa a configuração do modo D, então estas mudanças NÃO valem nele. Para editar o que vale no "
    "Bluetooth, desconecte o receptor e ligue o cabo USB com a chave em D.":
        "Warning: the controller is connected over Bluetooth, but you are editing the X-mode configuration (receiver). "
        "Bluetooth uses the D-mode configuration, so these changes do NOT apply there. To edit what applies on "
        "Bluetooth, unplug the receiver and connect the USB cable with the switch on D.",
    "Somente leitura no Bluetooth: ligue o cabo USB (chave em D) para mudar.":
        "Read-only over Bluetooth: connect the USB cable (switch on D) to change it.",
    "Controle conectado pelo Bluetooth, que não permite ler nem gravar a configuração.":
        "Controller connected over Bluetooth, which cannot read or write the configuration.",
    "Mostrando a última configuração lida pelo cabo, em {} (somente leitura); é a que vale no Bluetooth. Para mudar, "
    "ligue o cabo USB com a chave em D.":
        "Showing the last configuration read over the cable, on {} (read-only); it is the one Bluetooth uses. To "
        "change it, connect the USB cable with the switch on D.",
    "Ligue o cabo USB (chave em D) uma vez para o programa guardar e mostrar a configuração.":
        "Connect the USB cable (switch on D) once so the program keeps and shows the configuration.",
    "Bateria: {}%.": "Battery: {}%.",
    "Bluetooth: somente leitura.": "Bluetooth: read-only.",
    "Macros": "Macros",
    "Macro": "Macro",
    "Macro {}": "Macro {}",
    "Gravar no controle": "Write to controller",
    "Ler do controle": "Read from controller",
    "Disparar com o botão": "Triggered by",
    "Repetições": "Repeats",
    "Até apertar de novo": "Until pressed again",
    "Intervalo entre repetições": "Pause between repeats",
    "Apagar esta macro": "Delete this macro",
    "Passos": "Steps",
    "+ Passo": "+ Step",
    "Duplicar": "Duplicate",
    "Remover": "Remove",
    "Duração do passo": "Step duration",
    "Botões apertados neste passo": "Buttons held in this step",
    "Macros lidas do controle.": "Macros read from the controller.",
    "Lendo as macros…": "Reading the macros…",
    "Lendo as macros do controle…": "Reading the macros from the controller…",
    "Gravando as macros…": "Writing the macros…",
    "✓ Macros gravadas no controle e verificadas.": "✓ Macros written to the controller and verified.",
    "As macros só podem ser editadas no modo XInput: desligue o controle e ligue-o só com Home.":
        "Macros can only be edited in XInput mode: switch the controller off and on again with Home alone.",
    "Este controle não tem macros editáveis aqui.": "This controller has no macros to edit here.",
    "As macros tocam quando o perfil está ativo no controle e você aperta o botão escolhido.":
        "A macro plays when its profile is active on the controller and you press its button.",
    "Há mudanças não gravadas.": "There are unwritten changes.",
    "Esta macro está vazia: clique em + Passo para começar.": "This macro is empty: click + Step to start.",
    "PR, PL, L4 e R4 sem função só acendem no modo DInput: desligue o controle e ligue-o segurando B + Home. Para "
    "editar e gravar (macros também), volte ao XInput ligando-o só com Home.":
        "PR, PL, L4 and R4 without a function only light up in DInput mode: switch the controller off and on again "
        "holding B + Home. To edit and write (macros too), go back to XInput by switching it on with Home alone.",
    "Pressionar botão": "Press a button",
    "Pressionar botões": "Press buttons",
    "ex.: nome do jogo": "e.g. game name",
    "Aperte no controle…": "Press it on the controller…",
    "pausa": "pause",
    "repete até apertar de novo": "repeats until pressed again",
    "Nenhum botão apertado.": "No button pressed.",
    "Nenhum botão apertado. PR, PL, L4 e R4 só são reconhecidos com um perfil custom ativo no controle (LED do perfil "
    "aceso); ou escolha-os na lista.":
        "No button pressed. PR, PL, L4 and R4 are only recognised with a custom profile active on the controller "
        "(profile LED on); or pick them in the list.",
    "Preparando o controle…": "Getting the controller ready…",
    "Restaurando os botões do perfil…": "Putting the profile's buttons back…",
    "Duas macros do Perfil {} usam o mesmo botão: escolha outro botão para uma delas.":
        "Two macros of Profile {} use the same button: pick another button for one of them.",
}
