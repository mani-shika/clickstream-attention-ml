chrome.runtime.onMessage.addListener(function (message, _sender, sendResponse) {
  if (!message || message.type !== "clickstream:send") {
    return false;
  }

  fetch(message.endpoint, {
    method: "POST",
    headers: { "Content-Type": "text/plain;charset=UTF-8" },
    body: message.body,
    credentials: "omit",
  })
    .then(function (response) {
      sendResponse({ ok: response.ok, retry: response.status >= 500 });
    })
    .catch(function () {
      sendResponse({ ok: false, retry: true });
    });

  return true;
});
