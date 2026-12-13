"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.humanizeCode = humanizeCode;
const vscode = require("vscode");
const child_process_1 = require("child_process");
const PROVIDER_DEFAULTS = {
    openai: { base_url: '', model: 'gpt-4o-mini' },
    deepseek: { base_url: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
    anthropic: { base_url: 'https://api.anthropic.com/v1', model: 'claude-3-5-sonnet-20241022' },
    groq: { base_url: 'https://api.groq.com/openai/v1', model: 'llama-3.2-90b-vision-preview' },
    together: { base_url: 'https://api.together.xyz/v1', model: 'meta-llama/Llama-3.2-70B-Instruct-Turbo' },
    ollama: { base_url: 'http://localhost:11434/v1', model: 'llama3.2' },
    custom: { base_url: '', model: '' },
};
function humanizeCode(source) {
    const config = vscode.workspace.getConfiguration('deai');
    const engine = config.get('engine', 'ast');
    const style = config.get('style', 'random');
    return new Promise((resolve, reject) => {
        const provider = config.get('provider', 'openai');
        const preset = PROVIDER_DEFAULTS[provider] || PROVIDER_DEFAULTS.custom;
        const options = engine === 'ai' ? {
            provider,
            api_key: config.get('apiKey', ''),
            base_url: config.get('baseUrl', '') || preset.base_url,
            model: config.get('model', '') || preset.model,
        } : {};
        const python = (0, child_process_1.spawn)('python', ['-I', '-m', 'deai', 'humanize', '--stdin']);
        python.stdin.on('error', reject);
        python.stdin.end(JSON.stringify({ source, engine, style, ...options }), 'utf8');
        python.stdout.setEncoding('utf8');
        python.stderr.setEncoding('utf8');
        let stdout = '';
        let stderr = '';
        python.stdout.on('data', (data) => {
            stdout += data.toString();
        });
        python.stderr.on('data', (data) => {
            stderr += data.toString();
        });
        python.on('close', (code) => {
            if (code !== 0) {
                reject(new Error(stderr || 'Python exited with code ' + code));
                return;
            }
            try {
                const result = JSON.parse(stdout.trim());
                if (typeof result?.output !== 'string') {
                    reject(new Error(result?.error || 'Invalid deai response'));
                }
                else {
                    resolve(result.output);
                }
            }
            catch {
                reject(new Error('Invalid JSON from deai CLI'));
            }
        });
        python.on('error', (err) => {
            reject(new Error('Failed to run Python: ' + err.message + '. Make sure deai is installed: pip install deai'));
        });
    });
}
//# sourceMappingURL=humanize.js.map