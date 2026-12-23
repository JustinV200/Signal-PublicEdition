"""CommandingSession: the commands that ask the live agent something: /model and its command list.

The base of ManagedSession, over HoldingSession.
"""

from claude_sessions.agents import AgentSession, CommandInfo
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.daemon.session.hold import SWITCHING_WORDS
from claude_sessions.daemon.session.holding import HoldingSession
from claude_sessions.models import (
    Launch,
    ModelRef,
    ModelRefused,
    Source,
    check_launch,
    load_choices,
    parse_ref,
    read_inputs,
    source_of,
)
from claude_sessions.models.abliterated import needs_restart
from claude_sessions.models.pins import checks

# Its tools are set when it starts, so this move can't be made live.
RESTART_WORDS = "Use the model menu to restart it on that model."


class CommandingSession(HoldingSession):
    """A session whose live agent can be asked to switch model and to list commands."""

    async def set_model(self, model: str, why: str | None = None) -> None:
        """Switch the live agent's model and keep it on the record, so a resume launches on it.

        Only a live agent switches: the agent checks the name, so a stopped one
        is refused rather than having an unchecked name stored for its next launch.
        Publishes a `state` event, so the tree shows the new model at once.

        Args:
            model: The model to switch to.
            why: The sentence kept as the reason; None keeps none, as the old model's is stale.

        Raises:
            SessionError: The agent isn't live (resume it), the rules or the agent refused
                the model (it keeps its current one, and the record is unchanged), it is
                another source's, the current or new model is abliterated, a local model's
                file fails its check, or the agent can't switch while open elsewhere.
        """
        self._refuse_while_switching()
        self._live_agent()
        ref = self._switchable_ref(model)
        await self._check_file(ref)
        self._refuse_while_switching()  # Again: the check let things change.
        agent = self._live_agent()
        ref = self._switchable_ref(model)
        try:
            await agent.set_model(ref.model)
        except Exception as error:
            raise SessionError(
                f"Couldn't switch {self.record.id} to model {model!r}: {error}"
            ) from error
        self.record.model = ref.stored
        self.record.model_why = why
        self.switch_note = None  # "It keeps <the old model>" is no longer true.
        self.set_state(self.record.state)  # Stamps, saves and publishes.

    def _switchable_ref(self, model: str) -> ModelRef:
        """`model` after the rules (capped at the ceiling), if the conversation can take it.

        Raises:
            SessionError: The rules refuse it, it is another source's, or it needs a restart.
        """
        inputs = read_inputs()
        try:
            ref = parse_ref(model)
            launch = Launch(ref, self.record.role.value, self.record.is_private)
            capped = check_launch(launch, inputs)
        except ModelRefused as error:
            raise SessionError(str(error)) from error
        current = source_of(self.record.model)
        if ref.source is not current:
            raise SessionError(
                f"A running conversation can't move from {current.title} to "
                f"{ref.source.title}. Use the model menu to restart it there."
            )
        if needs_restart(self.record.model, ref, inputs.choices.abliterated.marked):
            raise SessionError(RESTART_WORDS)
        # Only a capped name is replaced: "default" stays what the agent was asked for.
        return ModelRef(ref.source, capped.model) if capped.words else ref

    async def _check_file(self, ref: ModelRef) -> None:
        """A live switch starts no process, so a local target's file is looked at here: an
        abliterated one under a normal name must not run with a normal model's tools.

        Raises:
            SessionError: It fails the check.
        """
        if ref.source is not Source.LOCAL:
            return
        try:
            await checks.require(ref, load_choices())
        except (ModelRefused, OSError) as error:
            raise SessionError(str(error)) from error

    async def commands(self) -> list[CommandInfo]:
        """The live agent's commands (see AgentSession.commands).

        Raises:
            SessionError: The agent isn't live, or it couldn't list them.
        """
        agent = self._live_agent()
        try:
            return await agent.commands()
        except SessionError:
            raise
        except Exception as error:
            raise SessionError(f"Couldn't list {self.record.id}'s commands: {error}") from error

    def _live_agent(self) -> AgentSession:
        """The live agent, or SessionError telling the caller to resume."""
        if not self.is_live or self._agent is None:
            raise SessionError(
                f"Session {self.record.id} isn't running; use resume to continue it."
            )
        return self._agent

    def _refuse_while_switching(self) -> None:
        if self.hold is not None:
            raise SessionError(SWITCHING_WORDS)
