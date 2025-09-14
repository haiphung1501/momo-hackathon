# VISIDROID: Multimodal Test Script Generation Methodology

## Figure: VISIDROID: Test Script Generation with Multimodal Reasoning

The VISIDROID system takes a "Task Goal" as input and generates a "Test Script" through multimodal reasoning and interaction with mobile applications. The system leverages Large Language Models (LLMs) and Large Multimodal Models (LMMs) for comprehensive understanding and action generation.

## Main Flow (Runtime Phase):

### 1. Task Goal & Action Selection (1)

- **Input**: Task Goal (e.g., "Sort items in a list")
- **Action Selector** (LLM, labeled '1'): Receives the Task Goal and determines the next action
- **Input Sources**:
  - Current GUI state description
  - Action history
  - Task execution context

### 2. Execution

- **Executor**: Performs the selected action on the mobile device
- **Device Interaction**: Real/simulated mobile device provides feedback
- **Outputs**:
  - **UI Changes**: Sent to Observer
  - **Screenshot**: Sent to Verifier

### 3. Multimodal Observation (2)

- **Observer** (LLM, labeled '2'): Processes UI changes from the Executor
- **Function**: Updates the observation log with detected changes
- **Example**: "More buttons appeared after clicking 'More options'"

### 4. Multimodal Verification (3)

- **Verifier** (LMM, labeled '3'): Receives screenshot from the Executor
- **Multimodal Input**:
  - Visual information (screenshot)
  - Textual information (task goal, action history)
- **Function**: Determines if task is "completed" or "incomplete"
- **Decision Logic**:
  - If incomplete → loop back to Action Selector
  - If completed → proceed to Sequence of Actions

### 5. Sequence of Actions

- **Input**: Successful action sequences that completed the task
- **Output**: Collection of action steps taken to achieve the task goal

### 6. Sequence Ranking (5)

- **Sequence Ranking** (labeled '5'): Ranks action sequences based on:
  - Efficiency
  - Robustness
  - Completeness
  - User experience quality

### 7. Test Script Generation (6)

- **Test Script Generator** (labeled '6'): Converts ranked sequences into formal test scripts
- **Output**: Executable test scripts for automated testing

## Key Multimodal Components:

### Visual Processing Pipeline:

1. **Screenshot Capture**: Device captures current UI state
2. **Image Encoding**: Screenshots converted to base64 format
3. **Vision Model Processing**: GPT-4 Vision analyzes visual elements
4. **Visual-Textual Integration**: Combines visual understanding with textual context

### Multimodal Reasoning:

- **Verifier Component**: Uses `get_vision_assistant_message()` function
- **Model**: GPT-4-turbo-2024-04-09 with vision capabilities
- **Input Format**:
  ```json
  {
    "type": "text",
    "text": "Task description and context"
  },
  {
    "type": "image_url",
    "image_url": {"url": "data:image/png;base64,{image}", "detail": "low"}
  }
  ```

### State Management:

- **Current GUI State**: Maintains real-time UI state information
- **Action History**: Tracks all performed actions
- **Task Context**: Keeps task goal and progress information

## Data Flow:

### Feedback Loops:

1. **Executor → Observer**: UI Changes
2. **Executor → Verifier**: Screenshots
3. **Observer → Action Selector**: State change observations
4. **Verifier → Action Selector**: Task completion status
5. **Action Selector → Executor**: Next action commands

### Multimodal Integration Points:

- **Screenshot Analysis**: Visual understanding of UI state
- **Text-Vision Fusion**: Combining textual task descriptions with visual UI elements
- **Action Validation**: Using visual feedback to verify action success
- **Task Completion Detection**: Multimodal assessment of task status

## Key Innovations:

### 1. Multimodal Task Verification

- Uses vision models to understand UI state
- Combines visual and textual information for task completion assessment
- Provides more accurate task status than text-only approaches

### 2. Visual Action Planning

- Screenshot analysis informs action selection
- Visual context improves action relevance
- Reduces action failures through better understanding

### 3. Real-time Visual Feedback

- Continuous screenshot monitoring
- Immediate visual state assessment
- Adaptive action planning based on visual changes

### 4. Multimodal State Understanding

- Comprehensive UI element recognition
- Visual-textual correlation for better context
- Enhanced widget interaction understanding

## Technical Implementation:

### Vision API Integration:

```python
def get_vision_assistant_message(system_message, user_messages, base64_image=[]):
    # Processes both text and image inputs
    # Returns multimodal understanding of current state
```

### Screenshot Processing:

```python
def encode_image(image_path):
    # Converts screenshots to base64 for API transmission
    # Enables real-time visual analysis
```

### Multimodal Verification:

```python
def verify_action_result():
    # Analyzes screenshot with task context
    # Determines task completion status
    # Provides screen description for action planning
```

This methodology emphasizes the power of multimodal reasoning in mobile app testing, where visual understanding combined with textual task descriptions leads to more accurate and efficient test script generation.
