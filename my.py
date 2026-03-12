from environment import *
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional, Tuple
import time


class AgentDesire(ABC):
    """
    A structured sub-goal (DESIRE) used by the BDI loop.
    Students should select among available desires and build an intention for one desire at a time.

    Students are encouraged to create subclasses with their own logic for:
      - when the desire is achieved
      - when the desire becomes impossible
      - which blocks are relevant for this desire
    """

    def __init__(self, desire_id: str, description: str):
        self.desire_id = desire_id
        self.description = description


    @abstractmethod
    def is_achieved(self, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> bool:
        raise NotImplementedError()


    @abstractmethod
    def is_impossible(self, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> bool:
        raise NotImplementedError()


    @abstractmethod
    def get_desired_blocks(self) -> List[Block]:
        raise NotImplementedError()


    def __str__(self) -> str:
        return f"{self.desire_id}: {self.description}"


@dataclass
class PlaceBlockDesire(AgentDesire):
    block: Block
    support: Optional[Block]

    def __init__(self, block: Block, support: Optional[Block]):
        if support is None:
            description = f"Place {block} on table"
        else:
            description = f"Place {block} on {support}"

        super().__init__(desire_id=f"place-{block}", description=description)
        self.block = block
        self.support = support


    def is_achieved(self, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> bool:
        try:
            stack = current_world.get_stack(self.block)
            if self.support is None:
                return stack.is_on_table(self.block)
            return stack.is_on(self.block, self.support)
        except Exception:
            return False


    def is_impossible(self, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> bool:
        try:
            stack = current_world.get_stack(self.block)
        except Exception:
            # Block not in any stack - might be held or in transit, don't mark impossible
            return False

        if self.support is not None:
            try:
                current_world.get_stack(self.support)
            except Exception:
                # Support not in any stack - might be held or in transit, don't mark impossible
                return False

        if stack.is_locked(self.block) and not self.is_achieved(current_world, holding_block):
            return True

        return False


    def get_desired_blocks(self) -> List[Block]:
        return [self.block]


@dataclass
class BuildStackDesire(AgentDesire):
    stack_blocks: List[Block]

    def __init__(self, stack_blocks: List[Block]):
        super().__init__(
            desire_id="stack-" + "-".join([str(b) for b in stack_blocks]),
            description="Build stack: " + "-".join([str(b) for b in stack_blocks]),
        )
        self.stack_blocks = list(stack_blocks)


    def is_achieved(self, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> bool:
        if len(self.stack_blocks) == 0:
            return False

        try:
            bottom = self.stack_blocks[0]
            stack = current_world.get_stack(bottom)
            if not stack.is_on_table(bottom):
                return False

            for idx in range(1, len(self.stack_blocks)):
                if not stack.is_on(self.stack_blocks[idx], self.stack_blocks[idx - 1]):
                    return False

            return True
        except Exception:
            return False


    def is_impossible(self, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> bool:
        if len(self.stack_blocks) == 0:
            return True

        # Check if any block is completely missing and not being held
        # This indicates the block may have been destroyed or is inaccessible
        for b in self.stack_blocks:
            block_found = False
            for stack in current_world.get_stacks():
                if b in stack.get_blocks():
                    block_found = True
                    break
            # Block not in any stack and not being held - could be stashed/destroyed
            if not block_found and holding_block != b:
                # Check if block might be in stashed state (dynamic environment)
                # For now, don't mark as impossible - it might be retrievable
                pass

        if self.is_achieved(current_world, holding_block):
            return False

        for idx, b in enumerate(self.stack_blocks):
            try:
                block_stack = current_world.get_stack(b)
                if block_stack.is_locked(b):
                    # A locked block is impossible to move — if it's not in
                    # its correct target position, the stack can never be built.
                    expected_support = None if idx == 0 else self.stack_blocks[idx - 1]
                    if expected_support is None:
                        if not block_stack.is_on_table(b):
                            return True
                    else:
                        if not block_stack.is_on(b, expected_support):
                            return True
            except Exception:
                # Block might be held by agent or in transit - not necessarily impossible
                pass

        return False


    def get_desired_blocks(self) -> List[Block]:
        return list(self.stack_blocks)


@dataclass
class BuildRowDesire(AgentDesire):
    row_blocks: List[Block]
    row_level: int

    def __init__(self, row_blocks: List[Block], row_level: int):
        super().__init__(
            desire_id=f"row-{row_level}-" + "-".join([str(b) for b in row_blocks]),
            description=f"Build row at level {row_level}: " + "-".join([str(b) for b in row_blocks]),
        )
        self.row_blocks = list(row_blocks)
        self.row_level = row_level


    def is_achieved(self, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> bool:
        if len(self.row_blocks) == 0:
            return False

        used_stack_bases = set()
        for block in self.row_blocks:
            try:
                stack = current_world.get_stack(block)
            except Exception:
                return False

            blocks = stack.get_blocks()
            if block not in blocks:
                return False

            if blocks.index(block) != self.row_level:
                return False

            stack_base = stack.get_bottom_block()
            if stack_base in used_stack_bases:
                return False

            used_stack_bases.add(stack_base)

        return True


    def is_impossible(self, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> bool:
        if len(self.row_blocks) == 0:
            return True

        stack_to_row_blocks = {}
        for b in self.row_blocks:
            try:
                block_stack = current_world.get_stack(b)
            except Exception:
                # Block might be held or in transit - don't mark impossible
                continue

            if block_stack.is_locked(b):
                block_level = block_stack.get_blocks().index(b)
                if block_level != self.row_level:
                    return True

            stack_base = block_stack.get_bottom_block()
            if stack_base not in stack_to_row_blocks:
                stack_to_row_blocks[stack_base] = []
            stack_to_row_blocks[stack_base].append(b)

        if self.is_achieved(current_world, holding_block):
            return False

        for stack_base, row_blocks_in_stack in stack_to_row_blocks.items():
            if len(row_blocks_in_stack) <= 1:
                continue

            locked_row_targets_in_same_stack = []
            for b in row_blocks_in_stack:
                try:
                    if current_world.get_stack(b).is_locked(b):
                        locked_row_targets_in_same_stack.append(b)
                except Exception:
                    # Block might be held - don't mark impossible
                    pass

            # Row semantics require target row blocks to end up on distinct stacks.
            # If at least two row-target blocks are already locked in the same stack,
            # they cannot be separated anymore, so the row desire is impossible.
            # Note: this does NOT count locked support blocks under the row level.
            if len(locked_row_targets_in_same_stack) >= 2:
                return True

        return False


    def get_desired_blocks(self) -> List[Block]:
        return list(self.row_blocks)

class MyAgent(BlocksWorldAgent):

    MODE_IDLE = "IDLE"
    MODE_COMMITTED = "COMMITTED"

    def __init__(self, name: str, target_state: BlocksWorld):
        super(MyAgent, self).__init__(name=name)

        self.target_state = target_state

        """
        The agent's belief about the world state. Initially, the agent has no belief about the world state.
        """
        self.belief: BlocksWorld = None

        """
        The agent's current desire. It is expressed as a list of blocks for which the agent wants to make a plan to bring to their corresponding
        configuration in the target state. 
        The list can contain a single block or a sequence of blocks that represent: (i) a stack of blocks, (ii) a row of blocks (e.g. going level by level).
        """
        self.current_desire: Optional[AgentDesire] = None

        """
        The set of possible desires (sub-goals) extracted from the target world.
        One desire corresponds to putting one block into its target relation (on table or on another block).
        """
        self.desire_pool: List[AgentDesire] = []

        """
        The current intention is the agent plan (sequence of actions) that the agent is executing to achieve the current desire.
        """
        self.current_intention: List[BlocksWorldAction] = []

        self.mode: str = MyAgent.MODE_IDLE
        self.last_action: Optional[BlocksWorldAction] = None
        self.last_failure_reason: Optional[str] = None

        self._initialize_desire_pool_from_target()


    def response(self, perception: BlocksWorldPerception) -> BlocksWorldAction:
        ## if the perceived state contains the target state, the agent has achieved its goal
        if perception.current_world.contains_world(self.target_state):
            return AgentCompleted()
        
        ## revise the agents beliefs based on the perceived state
        self.revise_beliefs(
            perception.current_world,
            perception.previous_action_succeeded,
            perception.previous_action_message,
        )

        if self.mode == MyAgent.MODE_COMMITTED and self.current_desire:
            if self._is_desire_achieved(self.current_desire, perception.current_world, perception.holding_block):
                self._drop_current_desire("desire achieved")
            elif self._is_desire_impossible(self.current_desire, perception.current_world, perception.holding_block):
                self._drop_current_desire("desire became impossible in current world")

        if self.mode == MyAgent.MODE_IDLE:
            selected_desire = self._select_next_desire(perception.current_world, perception.holding_block)
            if selected_desire is None:
                self.last_failure_reason = "NO_DESIRE_SELECTED"
                self.last_action = NoAction()
                return self.last_action

            self.current_desire = selected_desire
            self.current_intention = []
            self.mode = MyAgent.MODE_COMMITTED

        if self.mode == MyAgent.MODE_COMMITTED and self.current_desire and len(self.current_intention) == 0:
            self.current_intention = self._plan_for_current_desire(perception.current_world, perception.holding_block)
            if len(self.current_intention) == 0:
                self._drop_current_desire("no plan available for committed desire")
                self.last_action = NoAction()
                return self.last_action

        if self.mode == MyAgent.MODE_COMMITTED and self.current_desire and len(self.current_intention) > 0:
            next_action = self.current_intention[0]

            if self._can_apply_action(next_action, perception.current_world, perception.holding_block):
                self.last_action = self.current_intention.pop(0)
                return self.last_action

            self.current_intention = self._plan_for_current_desire(perception.current_world, perception.holding_block)
            if len(self.current_intention) == 0:
                self._drop_current_desire("intention invalidated and replan failed")
                self.last_action = NoAction()
                return self.last_action

            next_action = self.current_intention[0]
            if self._can_apply_action(next_action, perception.current_world, perception.holding_block):
                self.last_action = self.current_intention.pop(0)
                return self.last_action

            self._drop_current_desire("replanned first action still not applicable")

        self.last_action = NoAction()
        return self.last_action


    def _can_apply_action(self, act: BlocksWorldAction, world: BlocksWorld, holding_block: Optional[Block]) -> bool:
        """
        Check if the action can be applied to the current world state.
        """
        ## create a clone of the world
        sim_world = world.clone()

        ## apply the action to the clone, surrpressing any exceptions
        try:
            ## locking can be performed at any time, so check if the action is a lock actio
            if act.get_type() == "lock":
                ## try to lock the block
                sim_world.lock(act.get_argument())
            else:
                if holding_block is None:
                    if act.get_type() == "putdown" or act.get_type() == "stack":
                        ## If we are not holding anything, we cannot putdown or stack a block
                        return False
                    
                    if act.get_type() == "pickup":
                        ## try to pickup the block
                        sim_world.pick_up(act.get_argument())
                    elif act.get_type() == "unstack":
                        ## try to unstack the block
                        sim_world.unstack(act.get_first_arg(), act.get_second_arg())
                else:
                    ## we are holding a block, so we can only putdown or stack
                    if act.get_type() == "pickup" or act.get_type() == "unstack":
                        ## If we are holding a block, we cannot pickup or unstack
                        return False

                    if act.get_type() == "putdown":
                        ## If we want to putdown the block we have to check if it's the same block we are holding
                        if act.get_argument() != holding_block:
                            return False
                        sim_world.put_down(act.get_argument(), sim_world.get_stacks()[-1])

                    if act.get_type() == "stack":
                        ## If we want to stack the block we have to check if it's the same block we are holding
                        if act.get_first_arg() != holding_block:
                            return False
                        ## try to stack the block
                        sim_world.stack(act.get_first_arg(), act.get_second_arg())
        except Exception as e:
            return False
        
        return True


    def _initialize_desire_pool_from_target(self) -> None:
        """
        Populate `self.desire_pool` with BuildStackDesire for each stack in the target world.
        """
        self.desire_pool = []
        for stack in self.target_state.get_stacks():
            self.desire_pool.append(BuildStackDesire(stack.get_blocks()))


    def _drop_current_desire(self, reason: str) -> None:
        if self.current_desire is not None:
            self.last_failure_reason = f"{reason} | desire={self.current_desire.desire_id} ({self.current_desire.description})"
        else:
            self.last_failure_reason = reason
        self.current_desire = None
        self.current_intention = []
        self.mode = MyAgent.MODE_IDLE


    def _select_next_desire(self, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> Optional[AgentDesire]:
        """
        Select an unachieved desire from the pool.
        Priority:
        1. If holding a block, find a desire that needs this block.
        2. Desires that are not impossible.
        """
        unachieved_desires = [d for d in self.desire_pool if not d.is_achieved(current_world, holding_block)]

        # 1. If holding a block, prioritize desires that use it
        if holding_block:
            for desire in unachieved_desires:
                if holding_block in desire.get_desired_blocks() and not desire.is_impossible(current_world, holding_block):
                    return desire

        # 2. Otherwise return the first possible unachieved desire
        for desire in unachieved_desires:
            if not desire.is_impossible(current_world, holding_block):
                return desire

        return None


    def _plan_for_current_desire(self, current_world: BlocksWorld, holding_block: Optional[Block]) -> List[BlocksWorldAction]:
        """
        Build a plan for the BuildStackDesire.
        Logic: 
        1. Find the first block in the target stack that is not correctly placed or not locked.
        2. If it is correctly placed but not clear, unstack the block above it.
        3. If it is correctly placed and clear but not locked, lock it.
        4. If it's not correctly placed, move it to its correct position.
        """
        if self.current_desire is None or not isinstance(self.current_desire, BuildStackDesire):
            return []

        target_blocks = self.current_desire.stack_blocks
        
        # 1. Identify the first block that needs attention (not correct OR not locked)
        for idx, block in enumerate(target_blocks):
            # Check if agent is holding THIS block
            if holding_block == block:
                expected_support = None if idx == 0 else target_blocks[idx-1]
                return self._plan_to_place_held_block(block, expected_support, current_world)

            try:
                stack = current_world.get_stack(block)
                expected_support = None if idx == 0 else target_blocks[idx-1]
                
                is_correct = False
                if expected_support is None:
                    if stack.is_on_table(block):
                        is_correct = True
                else:
                    # Safer check for stack.is_on
                    try:
                        if stack.is_on(block, expected_support):
                            is_correct = True
                    except (ValueError, IndexError):
                        is_correct = False
                
                if not is_correct:
                    # This is the block we need to move to its correct position
                    return self._plan_to_move_block(block, expected_support, current_world, holding_block)
                
                # If it is correct but not locked, check if it's clear
                if not stack.is_locked(block):
                    if stack.get_top_block() != block:
                        # Correct block is NOT clear. We MUST unstack the obstructer first.
                        top = stack.get_top_block()
                        below_top = stack.get_below(top)
                        return [Unstack(top, below_top)]
                    
                    # It is correct and clear. Lock it.
                    return [Lock(block)]
                    
            except Exception:
                # Block missing from stacks and NOT held by agent - could be stashed or elsewhere
                # We can't proceed with this desire if a required block is missing.
                # However, if it's just THIS block missing, we might try to find it (for later)
                # For now, we return empty to let the agent try another desire.
                return []

        return []

    def _plan_to_move_block(self, block: Block, support: Optional[Block], world: BlocksWorld, holding_block: Optional[Block]) -> List[BlocksWorldAction]:
        if holding_block:
            # If we are holding something else, put it down first
            # Choose a stack that isn't the one we are building? 
            # For simplicity, put it on any stack that is clear and not part of our current build if possible.
            # But the environment model usually has a 'put_down' that creates a new stack on the table.
            return [PutDown(holding_block)]

        stack = world.get_stack(block)
        if stack.get_top_block() != block:
            # Unstack whatever is on top
            top = stack.get_top_block()
            below_top = stack.get_below(top)
            return [Unstack(top, below_top)]
        
        # Block is clear.
        if support is None:
            # Should be on table. If we are here, it's NOT on table.
            # It must be on some other block.
            below = stack.get_below(block)
            return [Unstack(block, below)]
        else:
            # Should be on 'support'. 
            # First, is 'support' clear?
            support_stack = world.get_stack(support)
            if support_stack.get_top_block() != support:
                top = support_stack.get_top_block()
                below_top = support_stack.get_below(top)
                return [Unstack(top, below_top)]
            
            # Now both are clear.
            if stack.is_on_table(block):
                return [PickUp(block), Stack(block, support)]
            else:
                below = stack.get_below(block)
                return [Unstack(block, below), Stack(block, support)]

    def _plan_to_place_held_block(self, block: Block, support: Optional[Block], world: BlocksWorld) -> List[BlocksWorldAction]:
        if support is None:
            return [PutDown(block)]
        
        # Check if support is clear
        try:
            support_stack = world.get_stack(support)
            if support_stack.get_top_block() != support:
                # DEADLOCK PREVENTION: support is blocked, but we are holding 'block'.
                # We can't unstack the obstructer while holding 'block'.
                # We MUST put down 'block' first.
                return [PutDown(block)]
            return [Stack(block, support)]
        except Exception:
            # Support might be held or vanished... 
            # If it's held by someone else (not possible in single agent), or stashed.
            return [PutDown(block)]


    def _is_desire_achieved(self, desire: AgentDesire, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> bool:
        try:
            return desire.is_achieved(current_world, holding_block)
        except NotImplementedError:
            return False


    def _is_desire_impossible(self, desire: AgentDesire, current_world: BlocksWorld, holding_block: Optional[Block] = None) -> bool:
        try:
            return desire.is_impossible(current_world, holding_block)
        except NotImplementedError:
            return True


    def revise_beliefs(self, perceived_world_state: BlocksWorld, previous_action_succeeded: bool,
                      previous_action_message: Optional[str] = None):
        """
        TODO: revise internal agent structured depending on whether what the agent *expects* to be true 
        corresponds to what the agent perceives from the environment.
        :param perceived_world_state: the world state perceived by the agent
        :param previous_action_succeeded: whether the previous action succeeded or not
        """
        self.belief = perceived_world_state.clone()

        if previous_action_succeeded:
            if previous_action_message:
                self.last_failure_reason = f"last outcome: {previous_action_message}"
            return

        if self.mode == MyAgent.MODE_COMMITTED and self.current_desire:
            self.last_failure_reason = (
                f"last action failed while committed to {self.current_desire.desire_id}"
                + (f" | {previous_action_message}" if previous_action_message else "")
            )
        elif previous_action_message:
            self.last_failure_reason = f"last action failed | {previous_action_message}"


    def plan(self) -> Tuple[List[Block], List[BlocksWorldAction]]:
        """
        Deprecated compatibility shim for old lab skeleton.
        Planning must now be done through `_select_next_desire` and `_plan_for_current_desire`.
        """
        selected = self._select_next_desire(self.belief if self.belief is not None else self.target_state, None)
        if selected is None:
            return [], []
        self.current_desire = selected
        return selected.get_desired_blocks(), self._plan_for_current_desire(self.belief if self.belief is not None else self.target_state, None)


    def status_string(self):
        desire_info = "none" if self.current_desire is None else self.current_desire.description
        next_action = "none" if len(self.current_intention) == 0 else str(self.current_intention[0])
        return (
            f"{self} : MODE={self.mode} | DESIRE={desire_info} | "
            f"INTENTION_STEPS={len(self.current_intention)} | NEXT={next_action} | "
            f"LAST={self.last_action} | REASON={self.last_failure_reason}"
        )



class Tester(object):
    STEP_DELAY = 1.0
    TEST_SUITE = "tests/0e-large/"
    VERBOSE = True

    EXT = ".txt"
    SI  = "si"
    SF  = "sf"

    DYNAMICS_PROB = 0.0

    AGENT_NAME = "*A"

    def __init__(self):
        self._environment = None
        self._agents = []

        self._initialize_environment(Tester.TEST_SUITE)
        self._initialize_agents(Tester.TEST_SUITE)



    def _initialize_environment(self, test_suite: str) -> None:
        filename = test_suite + Tester.SI + Tester.EXT

        with open(filename) as input_stream:
            self._environment = DynamicEnvironment(
                BlocksWorld(input_stream=input_stream),
                verbose=Tester.VERBOSE,
                dynamics_prob=Tester.DYNAMICS_PROB,
            )


    def _initialize_agents(self, test_suite: str) -> None:
        filename = test_suite + Tester.SF + Tester.EXT

        agent_states = {}

        with open(filename) as input_stream:
            desires = BlocksWorld(input_stream=input_stream)
            agent = MyAgent(Tester.AGENT_NAME, desires)

            agent_states[agent] = desires
            self._agents.append(agent)

            self._environment.add_agent(agent, desires, None)

            if Tester.VERBOSE:
                print("Agent %s desires:" % str(agent))
                print(str(desires))


    def make_steps(self):
        if Tester.VERBOSE:
            print("\n\n================================================= INITIAL STATE:")
            print(str(self._environment))
            print("\n\n=================================================")
        else:
            print("Simulation started (verbose=False)")

        completed = False
        nr_steps = 0

        while not completed:
            completed = self._environment.step()

            time.sleep(Tester.STEP_DELAY)
            if Tester.VERBOSE:
                print(str(self._environment))

                for ag in self._agents:
                    print(ag.status_string())

            nr_steps += 1

            if Tester.VERBOSE:
                print("\n\n================================================= STEP %i completed." % nr_steps)

        if Tester.VERBOSE:
            print("\n\n================================================= ALL STEPS COMPLETED")
        else:
            print("Simulation completed in %i steps" % nr_steps)





if __name__ == "__main__":
    tester = Tester()
    tester.make_steps()