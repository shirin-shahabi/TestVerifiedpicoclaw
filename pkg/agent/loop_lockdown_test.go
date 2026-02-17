package agent

import (
	"context"
	"os"
	"testing"

	"github.com/sipeed/picoclaw/pkg/bus"
	"github.com/sipeed/picoclaw/pkg/config"
	"github.com/sipeed/picoclaw/pkg/providers"
)

type stubProvider struct{}

func (s *stubProvider) Chat(ctx context.Context, messages []providers.Message, tools []providers.ToolDefinition, model string, options map[string]interface{}) (*providers.LLMResponse, error) {
	return &providers.LLMResponse{Content: "ok", FinishReason: "stop"}, nil
}

func (s *stubProvider) GetDefaultModel() string { return "" }

func TestLockdownDisablesTools(t *testing.T) {
	t.Setenv("PICOCLAW_LOCKDOWN", "1")

	cfg := &config.Config{
		Agents: config.AgentsConfig{
			Defaults: config.AgentDefaults{
				Workspace:           t.TempDir(),
				RestrictToWorkspace: true,
				Model:               "openrouter/auto",
				MaxTokens:           1024,
				Temperature:         0.0,
				MaxToolIterations:   1,
			},
		},
	}

	msgBus := bus.NewMessageBus()
	al := NewAgentLoop(cfg, msgBus, &stubProvider{})

	if got := al.tools.Count(); got != 0 {
		t.Fatalf("expected 0 tools in lockdown mode, got %d", got)
	}

	// Ensure the env var doesn't leak into other tests when run without t.Setenv support.
	_ = os.Unsetenv("PICOCLAW_LOCKDOWN")
}

