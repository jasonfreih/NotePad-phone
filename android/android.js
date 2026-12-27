// The page's side of the Android app: presents the phone's folders and files in
// the shape the notepad already uses for browser folder access, and routes
// downloads and opened files to Android. Loaded only inside the app.
(() => {
  const native = window.NotepadNative;
  if (!native) return;
  const PIECE = 393216;   // a multiple of 3, so the base64 pieces simply follow on
  const picks = new Map();
  let counter = 0;
  const newId = () => Date.now().toString(36) + (counter++).toString(36);

  function call(json) {
    const reply = JSON.parse(json);
    if (reply.error) throw new DOMException(reply.message || reply.error, reply.error);
    return reply;
  }

  const base64 = (blob) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });

  async function send(blob) {
    const id = newId();
    try {
      call(native.append(id, ""));
      for (let at = 0; at < blob.size; at += PIECE) call(native.append(id, await base64(blob.slice(at, at + PIECE))));
    } catch (err) {
      native.discard(id);
      throw err;
    }
    return id;
  }

  class NativeFile {
    constructor(info) {
      this.kind = "file";
      this.name = info.name;
      this.uri = info.uri;
    }
    async getFile() {
      const info = call(native.stat(this.uri));
      const res = await fetch("/__doc?u=" + encodeURIComponent(this.uri), { cache: "no-store" });
      if (!res.ok) throw new DOMException(`${this.name} can't be read`, "NotReadableError");
      return new File([await res.blob()], this.name, { lastModified: info.modified, type: TYPES[this.name.split(".").pop().toLowerCase()] || "" });
    }
    async createWritable() {
      const uri = this.uri;
      const parts = [];
      return {
        async write(piece) { parts.push(piece && piece.type === "write" ? piece.data : piece); },
        async close() { call(native.commit(await send(new Blob(parts)), uri)); },
        async abort() { parts.length = 0; },
      };
    }
  }

  // Enough for an opened attachment to be offered to the right app.
  const TYPES = {
    pdf: "application/pdf", png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", gif: "image/gif", webp: "image/webp",
    txt: "text/plain", csv: "text/csv", json: "application/json", html: "text/html", zip: "application/zip",
    doc: "application/msword", xls: "application/vnd.ms-excel", ppt: "application/vnd.ms-powerpoint", msg: "application/vnd.ms-outlook",
    docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    pptx: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    mp3: "audio/mpeg", mp4: "video/mp4",
  };

  class NativeFolder {
    constructor(info) {
      this.kind = "directory";
      this.name = info.name;
      this.uri = info.uri;
      this.grant = info.grant;
      this.uid = info.grant;
    }
    entry(name, folder, create) {
      let info;
      try {
        info = call(native.find(this.uri, name));
      } catch (err) {
        if (err.name !== "NotFoundError" || !create) throw err;
        info = call(native.create(this.uri, name, folder));
      }
      if (info.dir !== folder) throw new DOMException(`${name} is not a ${folder ? "folder" : "file"}`, "TypeMismatchError");
      return info;
    }
    async getFileHandle(name, opts = {}) { return new NativeFile(this.entry(name, false, opts.create)); }
    async getDirectoryHandle(name, opts = {}) { return new NativeFolder(this.entry(name, true, opts.create)); }
    async removeEntry(name) {
      const info = call(native.find(this.uri, name));
      call(native.remove(info.uri, info.dir));
    }
    async queryPermission() { return native.allowed(this.grant) ? "granted" : "prompt"; }
    async requestPermission() { return native.allowed(this.grant) ? "granted" : "denied"; }
  }

  // notepad.json picked on its own: a folder that holds just that one file.
  class NativeSingleFile extends NativeFolder {
    constructor(info) { super(info); this.singleFile = true; }
    async getFileHandle() {
      const file = new NativeFile(this);
      const read = file.getFile.bind(file);
      // Moved or replaced by another copy: a file to choose again, not an
      // empty notepad to start writing.
      file.getFile = () => read().catch((err) => { throw err.name === "NotFoundError" ? new DOMException(err.message, "NotReadableError") : err; });
      return file;
    }
    async getDirectoryHandle(name) { throw new DOMException(`${name} was not found`, "NotFoundError"); }
    async removeEntry() { throw new DOMException("Not available for a single file", "NotAllowedError"); }
  }

  const toHandle = (info) => (info.single ? new NativeSingleFile(info) : new NativeFolder(info));

  function pick(folder) {
    return new Promise((resolve, reject) => {
      const id = newId();
      picks.set(id, (answer) => {
        if (answer) resolve(toHandle(JSON.parse(answer)));
        else reject(new DOMException("Nothing was chosen", "AbortError"));
      });
      native.pick(id, folder);
    });
  }

  window.showDirectoryPicker = () => pick(true);
  window.notepadAndroid = {
    pickFile: () => pick(false),
    picked(id, answer) {
      const done = picks.get(id);
      picks.delete(id);
      if (done) done(answer);
    },
    savedHandle() {
      const saved = native.remembered();
      return saved ? toHandle(JSON.parse(saved)) : null;
    },
    rememberHandle(handle) {
      native.remember(handle ? JSON.stringify({ name: handle.name, uri: handle.uri, grant: handle.grant, single: !!handle.singleFile }) : "");
    },
  };

  // Downloads ask where to save.
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    if (!this.hasAttribute("download") || !/^(blob|data):/.test(this.href)) return click.call(this);
    const name = this.download || "download";
    fetch(this.href).then((r) => r.blob()).then(send).then((id) => native.saveAs(id, name))
      .catch((err) => alert("Couldn't save the file: " + err.message));
  };

  // Links and files open in the phone's own apps rather than in a new tab. The
  // name comes from the attachment that was tapped, so the right app is offered.
  let tapped = "";
  document.addEventListener("click", (e) => {
    const link = e.target.closest && e.target.closest("a.note-attachment");
    if (link) tapped = link.getAttribute("download") || "";
    else if (!(e.target.closest && e.target.closest(".attachment-handler-dialog"))) tapped = "";
  }, true);
  function open(url) {
    if (!/^(blob|data):/.test(url)) { native.openLink(String(url)); return; }
    const name = tapped || "file";
    fetch(url).then((r) => r.blob()).then(async (blob) => native.view(await send(blob), name, blob.type))
      .catch((err) => alert("Couldn't open the file: " + err.message));
  }
  window.open = (url) => {
    if (url) open(url);
    return { opener: null, close() {}, location: { set href(value) { open(value); } } };
  };
})();
