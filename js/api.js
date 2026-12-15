/**
 * Backend adapter for the Flask compiler API.
 */
const TCDSL_API = {
  endpoint: "/api/compile",

  async compile({ source, inputs, run }) {
    const response = await fetch(this.endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source, inputs, run })
    });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(body?.error || `Compiler service returned HTTP ${response.status}.`);
    }
    return response.json();
  }
};
