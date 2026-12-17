const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("ragops", {
  loadResults: () => ipcRenderer.invoke("results:load"),
  checkServices: () => ipcRenderer.invoke("services:check"),
  run: (name) => ipcRenderer.invoke("run:start", name),
  cancel: () => ipcRenderer.invoke("run:cancel"),
  onProgress: (callback) => ipcRenderer.on("run:progress", (_event, progress) => callback(progress)),
});
