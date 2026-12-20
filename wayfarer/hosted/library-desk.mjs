// Shared by room hosts and participants with an admitted Wayfarer transport.

export function libraryDesk(commonsOrigin, send = fetch) {
  const origin = new URL(commonsOrigin).origin;
  async function call(path, data) {
    const response = await send(new URL(path, origin), {
      method: data === undefined ? "GET" : "POST",
      ...(data === undefined ? {} : {headers: {"Content-Type":"application/json"}, body: JSON.stringify(data)}),
      redirect: "error",
    });
    if (!response.ok) throw new Error("Library request returned " + response.status);
    return response.json();
  }
  return {
    ask: (question, limit = 4) => call("/api/library/ask", {question, limit}),
    read: (source, line, column = 0) => call("/api/library/passage", {source,line,column}),
    locate: () => call("/api/library/location"),
  };
}
