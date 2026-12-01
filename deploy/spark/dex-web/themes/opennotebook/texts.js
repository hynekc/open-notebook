// Texty přihlašovací stránky v jazyce Open Notebooku.
// Autor: Hynek Cihlář (Bc. Hynek Cihlář)
//
// Jazyk se čte i ukládá pod klíčem i18nextLng – stejně jako v aplikaci
// (stránka běží na stejné adrese), takže volba z přihlášení platí i v aplikaci
// a naopak. Seznam jazyků odpovídá frontend/src/lib/locales/index.ts.
(function () {
  var LANGUAGES = [
    ['cs-CZ', 'Čeština'], ['en-US', 'English'], ['de-DE', 'Deutsch'], ['es-ES', 'Español'],
    ['fr-FR', 'Français'], ['it-IT', 'Italiano'], ['pl-PL', 'Polski'], ['pt-BR', 'Português'],
    ['ru-RU', 'Русский'], ['tr-TR', 'Türkçe'], ['ca-ES', 'Català'], ['zh-CN', '简体中文'],
    ['zh-TW', '繁體中文'], ['ja-JP', '日本語'], ['bn-IN', 'বাংলা']
  ];
  // title, username, email, password, submit, method, other, invalid, again,
  // unavailable, noscript, localAccount, domainAccount, language
  var KEYS = ['title', 'username', 'email', 'password', 'submit', 'method', 'other', 'invalid', 'again',
    'unavailable', 'noscript', 'localAccount', 'domainAccount', 'language'];
  var T = {
    'cs-CZ': ['Přihlášení', 'Uživatelské jméno', 'E-mail', 'Heslo', 'Přihlásit se', 'Způsob přihlášení',
      'Přihlásit se jiným způsobem', 'Nesprávné jméno nebo heslo.', 'Zkusit se přihlásit znovu',
      'Přihlašovací služba neodpovídá. Zkuste to za chvíli znovu.', 'Bez JavaScriptu zvolte způsob přihlášení:',
      'Místní účet (e-mail)', 'Doménový účet', 'Jazyk'],
    'en-US': ['Sign in', 'Username', 'Email', 'Password', 'Sign in', 'Sign-in method', 'Sign in another way',
      'Wrong username or password.', 'Try signing in again',
      'The sign-in service is not responding. Try again in a moment.', 'Without JavaScript, choose how to sign in:',
      'Local account (email)', 'Domain account', 'Language'],
    'de-DE': ['Anmelden', 'Benutzername', 'E-Mail', 'Passwort', 'Anmelden', 'Anmeldeart', 'Auf andere Weise anmelden',
      'Falscher Benutzername oder falsches Passwort.', 'Erneut anmelden',
      'Der Anmeldedienst antwortet nicht. Versuchen Sie es gleich noch einmal.', 'Ohne JavaScript die Anmeldeart wählen:',
      'Lokales Konto (E-Mail)', 'Domänenkonto', 'Sprache'],
    'es-ES': ['Iniciar sesión', 'Nombre de usuario', 'Correo electrónico', 'Contraseña', 'Iniciar sesión',
      'Método de inicio de sesión', 'Iniciar sesión de otra forma', 'Usuario o contraseña incorrectos.',
      'Volver a iniciar sesión', 'El servicio de inicio de sesión no responde. Inténtalo de nuevo en un momento.',
      'Sin JavaScript, elige cómo iniciar sesión:', 'Cuenta local (correo)', 'Cuenta de dominio', 'Idioma'],
    'fr-FR': ['Connexion', "Nom d'utilisateur", 'E-mail', 'Mot de passe', 'Se connecter', 'Mode de connexion',
      'Se connecter autrement', "Nom d'utilisateur ou mot de passe incorrect.", 'Réessayer de se connecter',
      'Le service de connexion ne répond pas. Réessayez dans un instant.', 'Sans JavaScript, choisissez le mode de connexion :',
      'Compte local (e-mail)', 'Compte de domaine', 'Langue'],
    'it-IT': ['Accesso', 'Nome utente', 'E-mail', 'Password', 'Accedi', 'Modalità di accesso', 'Accedi in un altro modo',
      'Nome utente o password errati.', 'Riprova ad accedere',
      'Il servizio di accesso non risponde. Riprova tra un momento.', 'Senza JavaScript, scegli come accedere:',
      'Account locale (e-mail)', 'Account di dominio', 'Lingua'],
    'pl-PL': ['Logowanie', 'Nazwa użytkownika', 'E-mail', 'Hasło', 'Zaloguj się', 'Sposób logowania',
      'Zaloguj się w inny sposób', 'Nieprawidłowa nazwa użytkownika lub hasło.', 'Spróbuj zalogować się ponownie',
      'Usługa logowania nie odpowiada. Spróbuj ponownie za chwilę.', 'Bez JavaScriptu wybierz sposób logowania:',
      'Konto lokalne (e-mail)', 'Konto domenowe', 'Język'],
    'pt-BR': ['Entrar', 'Nome de usuário', 'E-mail', 'Senha', 'Entrar', 'Forma de entrar', 'Entrar de outra forma',
      'Usuário ou senha incorretos.', 'Tentar entrar novamente',
      'O serviço de login não está respondendo. Tente novamente em instantes.', 'Sem JavaScript, escolha como entrar:',
      'Conta local (e-mail)', 'Conta de domínio', 'Idioma'],
    'ru-RU': ['Вход', 'Имя пользователя', 'Эл. почта', 'Пароль', 'Войти', 'Способ входа', 'Войти другим способом',
      'Неверное имя пользователя или пароль.', 'Попробовать войти снова',
      'Служба входа не отвечает. Повторите попытку чуть позже.', 'Без JavaScript выберите способ входа:',
      'Локальная учётная запись (эл. почта)', 'Доменная учётная запись', 'Язык'],
    'tr-TR': ['Giriş', 'Kullanıcı adı', 'E-posta', 'Parola', 'Giriş yap', 'Giriş yöntemi', 'Başka bir yolla giriş yap',
      'Kullanıcı adı veya parola yanlış.', 'Yeniden giriş yapmayı dene',
      'Giriş hizmeti yanıt vermiyor. Birazdan yeniden deneyin.', "JavaScript olmadan giriş yöntemini seçin:",
      'Yerel hesap (e-posta)', 'Etki alanı hesabı', 'Dil'],
    'ca-ES': ['Inici de sessió', "Nom d'usuari", 'Correu electrònic', 'Contrasenya', 'Inicia la sessió',
      "Mètode d'inici de sessió", "Inicia la sessió d'una altra manera", "Nom d'usuari o contrasenya incorrectes.",
      'Torna a iniciar la sessió', "El servei d'inici de sessió no respon. Torna-ho a provar d'aquí a un moment.",
      'Sense JavaScript, tria com iniciar la sessió:', 'Compte local (correu)', 'Compte de domini', 'Idioma'],
    'zh-CN': ['登录', '用户名', '电子邮件', '密码', '登录', '登录方式', '使用其他方式登录', '用户名或密码错误。', '重新登录',
      '登录服务没有响应，请稍后再试。', '未启用 JavaScript 时，请选择登录方式：', '本地帐户（电子邮件）', '域帐户', '语言'],
    'zh-TW': ['登入', '使用者名稱', '電子郵件', '密碼', '登入', '登入方式', '使用其他方式登入', '使用者名稱或密碼錯誤。', '重新登入',
      '登入服務沒有回應，請稍後再試。', '未啟用 JavaScript 時，請選擇登入方式：', '本機帳戶（電子郵件）', '網域帳戶', '語言'],
    'ja-JP': ['ログイン', 'ユーザー名', 'メールアドレス', 'パスワード', 'ログイン', 'ログイン方法', '別の方法でログイン',
      'ユーザー名またはパスワードが正しくありません。', 'もう一度ログイン',
      'ログインサービスが応答しません。しばらくしてからもう一度お試しください。', 'JavaScript なしの場合はログイン方法を選択してください:',
      'ローカルアカウント（メール）', 'ドメインアカウント', '言語'],
    'bn-IN': ['সাইন ইন', 'ব্যবহারকারীর নাম', 'ইমেল', 'পাসওয়ার্ড', 'সাইন ইন করুন', 'সাইন ইনের পদ্ধতি', 'অন্যভাবে সাইন ইন করুন',
      'ভুল ব্যবহারকারীর নাম বা পাসওয়ার্ড।', 'আবার সাইন ইন করার চেষ্টা করুন',
      'সাইন-ইন পরিষেবা সাড়া দিচ্ছে না। একটু পরে আবার চেষ্টা করুন।', 'JavaScript ছাড়া সাইন ইনের পদ্ধতি বেছে নিন:',
      'স্থানীয় অ্যাকাউন্ট (ইমেল)', 'ডোমেন অ্যাকাউন্ট', 'ভাষা']
  };
  var STORAGE_KEY = 'i18nextLng';

  // Stejné přiřazení jako v aplikaci: „cs“ -> „cs-CZ“, neznámý jazyk -> angličtina
  function supported(code) {
    if (!code) return null;
    code = String(code);
    for (var i = 0; i < LANGUAGES.length; i++) {
      if (LANGUAGES[i][0].toLowerCase() === code.toLowerCase()) return LANGUAGES[i][0];
    }
    var base = code.slice(0, 2).toLowerCase();
    if (base === 'zh') return /tw|hk|hant/i.test(code) ? 'zh-TW' : 'zh-CN';
    for (var j = 0; j < LANGUAGES.length; j++) {
      if (LANGUAGES[j][0].slice(0, 2).toLowerCase() === base) return LANGUAGES[j][0];
    }
    return null;
  }

  var stored = null;
  try { stored = localStorage.getItem(STORAGE_KEY); } catch (e) {}
  var current = supported(stored) || supported(navigator.language) || 'en-US';

  window.onText = function (key) {
    var index = KEYS.indexOf(key);
    if (index === -1) return key;
    return (T[current] || T['en-US'])[index] || T['en-US'][index];
  };
  window.onLanguage = function () { return current; };

  function apply() {
    document.documentElement.lang = current;
    Array.prototype.forEach.call(document.querySelectorAll('[data-t]'), function (el) {
      el.textContent = window.onText(el.getAttribute('data-t'));
    });
    // Názvy způsobů přihlášení podle typu (v Dexu jsou pevně dané)
    Array.prototype.forEach.call(document.querySelectorAll('input[name="on-method"]'), function (el) {
      var name = el.parentNode && el.parentNode.querySelector('span');
      if (!name) return;
      var type = el.getAttribute('data-type');
      if (type === 'local') name.textContent = window.onText('localAccount');
      if (type === 'ldap') {
        var suffix = (name.getAttribute('data-name') || '').match(/\(([^)]+)\)\s*$/);
        name.textContent = window.onText('domainAccount') + (suffix ? ' (' + suffix[1] + ')' : '');
      }
    });
    // Popisek jména na stránce s chybou: místní účet = e-mail
    var pwLabel = document.getElementById('on-password-login-label');
    if (pwLabel) {
      var local = /\/auth\/local\/login$/.test(window.location.pathname);
      pwLabel.textContent = window.onText(local ? 'email' : 'username');
    }
    if (typeof window.onLanguageChanged === 'function') window.onLanguageChanged();
    var select = document.getElementById('on-language');
    if (select) select.value = current;
  }

  function buildSwitcher() {
    var host = document.getElementById('on-language-host');
    if (!host) return;
    var label = document.createElement('label');
    label.className = 'on-language';
    var text = document.createElement('span');
    text.setAttribute('data-t', 'language');
    var select = document.createElement('select');
    select.id = 'on-language';
    LANGUAGES.forEach(function (lang) {
      var option = document.createElement('option');
      option.value = lang[0];
      option.textContent = lang[1];
      select.appendChild(option);
    });
    select.addEventListener('change', function () {
      current = select.value;
      try { localStorage.setItem(STORAGE_KEY, current); } catch (e) {}
      apply();
    });
    label.appendChild(text);
    label.appendChild(select);
    host.appendChild(label);
  }

  function start() {
    buildSwitcher();
    apply();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
})();
