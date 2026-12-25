"""DKT 推理：根据学生作答序列预测各知识点掌握概率。"""


def get_student_predictions(dkt_model, student_items, knowledge_n):
    # 惰性导入 torch / numpy，避免模块导入即加载重型依赖
    import numpy as np
    import torch

    dkt_model.eval()
    pred_matrix_list = []
    exercise_seq = []
    h = None

    with torch.no_grad():
        for item in student_items:
            knowledge = torch.zeros(knowledge_n)
            for code in item.knowledge_code:
                # 重要：Data_Loader 已经映射好了，直接用 code，不要 -1
                if 0 <= code < knowledge_n:
                    knowledge[code] = 1.0

            score = torch.FloatTensor([float(item.score)])
            s, all_logits, h = dkt_model(knowledge, score, h)

            # 记录概率
            probs = torch.sigmoid(all_logits).view(-1).cpu().numpy()
            pred_matrix_list.append(probs)

            main_k_idx = item.knowledge_code[0] if item.knowledge_code else 0
            exercise_seq.append({
                'score': item.score,
                'concept_idx': main_k_idx
            })

    return np.array(pred_matrix_list).T, exercise_seq
