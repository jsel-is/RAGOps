const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("ragops", {
  loadResults: () => ipcRenderer.invoke("results:load"),
  checkServices: () => ipcRenderer.invoke("services:check"),
  run: (name) => ipcRenderer.invoke("run:start", name),
  cancel: () => ipcRenderer.invoke("run:cancel"),
  getLive: () => ipcRenderer.invoke("live:get"),
  startApi: () => ipcRenderer.invoke("live:start"),
  stopApi: () => ipcRenderer.invoke("live:stop"),
  ask: (question) => ipcRenderer.invoke("live:ask", question),
  onSamples: (callback) => ipcRenderer.on("live:samples", (_event, live) => callback(live)),
  onProgress: (callback) => ipcRenderer.on("run:progress", (_event, progress) => callback(progress)),
});
